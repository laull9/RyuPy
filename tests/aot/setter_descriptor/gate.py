# 只写描述符的独立差分门。CP 基线始终为原版全包；CIL 仅验证显式标注的隔离依赖子图。
# 不改变正式项目入口；未验证的导入、视图与算法不得计入全包支持。
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TOOLS = runpy.run_path(str(HERE.parents[1] / "projects/compiled_class_graph.py"))
VIEWS = runpy.run_path(str(HERE.parent / "ordinary_mi/view_gate.py"))
require = TOOLS["require"]
WITNESSES = {
    "networkx.classes.graph": ["_CachedPropertyResetterAdj.__set__", "_CachedPropertyResetterNode.__set__",
                               "Graph.__init__", "Graph.add_edge", "Graph.adj", "Graph.nodes"],
    "networkx.classes.digraph": ["_CachedPropertyResetterAdjAndSucc.__set__", "_CachedPropertyResetterPred.__set__",
                                 "DiGraph.__init__", "DiGraph.add_edge", "DiGraph.adj", "DiGraph.succ", "DiGraph.pred"],
    "networkx.classes.coreviews": ["AtlasView.__init__", "AdjacencyView.__getitem__", "AtlasView.__getitem__"],
    "networkx.classes.reportviews": ["NodeView.__init__", "NodeView.__len__"],
}


EDGES = {
    "networkx.classes.graph": ["Graph.__init__", "Graph.add_edge", "Graph.edges"],
    "networkx.classes.digraph": ["DiGraph.__init__", "DiGraph.add_edge", "DiGraph.out_edges", "DiGraph.in_edges"],
    "networkx.classes.reportviews": ["OutEdgeView.__init__", "OutEdgeView.__getitem__", "OutEdgeView.__call__",
                                     "InEdgeView.__init__", "InEdgeView.__getitem__", "InEdgeView.__contains__",
                                     "OutEdgeDataView.__init__", "OutEdgeDataView.__contains__",
                                     "OutMultiEdgeDataView.__init__"],
}


def stage(whole, case):
    # 只为隔离门设置缩小的导入边界，绝不把这些文件放进原应用、正式打包或运行时。
    source, target = whole / "networkx", case / "networkx"
    (target / "classes").mkdir(parents=True)
    for path in ("classes/graph.py", "classes/digraph.py", "classes/coreviews.py", "exception.py"):
        shutil.copyfile(source / path, target / path)
    shutil.copyfile(source / "classes/reportviews.py", target / "classes/reportviews.py")
    (target / "classes/__init__.py").touch()
    (target / "convert.py").touch()
    # add_edge 消费的缓存清理函数保留原始字节；不导入配置、派发器和格式转换链。
    misc = (source / "utils/misc.py").read_bytes()
    clear, = [n for n in ast.parse(misc).body if isinstance(n, ast.FunctionDef) and n.name == "_clear_cache"]
    (target / "__init__.py").write_bytes(b"".join(misc.splitlines(keepends=True)[clear.lineno - 1:clear.end_lineno]))


def profile(root, entry, target):
    sys.path.insert(0, str(root))
    names = {"graph_entry": WITNESSES, "edge_entry": EDGES}.get(entry.stem, {
        "__main__": ["Setter.__init__", "Setter.__set__", "change", "Order.total"]})
    counts = Counter()
    files = {}

    def trace(frame, event, _):
        if event != "call":
            return
        module = frame.f_globals.get("__name__")
        code = frame.f_code
        if code.co_qualname in names.get(module, ()):
            key = module, code.co_qualname, code.co_firstlineno
            counts[key] += 1
            files[key] = Path(code.co_filename).resolve()

    sys.setprofile(trace)
    try:
        runpy.run_path(str(entry), run_name="__main__")
    finally:
        sys.setprofile(None)
    rows = []
    for (module, name, line), count in sorted(counts.items()):
        path = entry if module == "__main__" else root.joinpath(*module.split(".")).with_suffix(".py")
        require(path == files[module, name, line], "wrong CP source")
        tree = ast.parse(path.read_bytes())
        owner, _, method = name.rpartition(".")
        if owner:
            tree, = [cls for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == owner]
        fn, = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == method]
        require(min([fn.lineno] + [d.lineno for d in fn.decorator_list]) == line, name)
        rows.append(dict(module=module, qualname=name, first_line=line, definition=fn.lineno, end=fn.end_lineno,
                         calls=count, file=path.relative_to(root).as_posix()))
    require(len(rows) == sum(map(len, names.values())), "missing CP witness")
    target.write_text(json.dumps(dict(cp_modules=sorted(set(names) | {"__main__"}), cp_witnesses=rows)))


def run(args, cwd, env=None, timeout=300):
    return VIEWS["run"](args, cwd, env, timeout)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def record(destination, stem, expected, reference, details, events=None, managed=None, loader=None):
    if events:
        rows = [json.loads(line) for line in events.read_text().splitlines()]
        result = TOOLS["compare"](reference, rows)
        require(not result["cp_modules_without_cil_statement"] and not result["cil_unknown"], result)
        for module in reference["cp_modules"]:
            path = details["entry"] if module == "__main__" else module.split(".")[-1]
            hits = [e for e in rows if e["kind"] == "module" and e["module"] == module]
            require(len(hits) == 1 and Path(hits[0]["file"]).name == path + ".py", hits)
        details.update(result, entries_sha256=digest(events))
    VIEWS["save_evidence"](destination, stem, expected, reference, details, events, managed, loader)
    print(json.dumps(details), flush=True)


def check(base, whole, stem, args):
    case = base / stem
    case.mkdir()
    entry = whole / (stem + ".py")
    shutil.copyfile(HERE / entry.name, entry)
    shutil.copyfile(entry, case / entry.name)
    if stem != "fields":
        stage(whole, case)
    ref = base / (stem + ".json")
    cp = [sys.executable, "-IBS"]
    clean = cp + ["-c", "import sys,runpy;sys.path.insert(0,'.');runpy.run_path(sys.argv[1],run_name='__main__')",
                  entry.name]
    expected = run(clean, whole)
    require(expected == run(cp + [__file__, "--profile", whole, entry, ref], whole), "profile changed output")
    require(expected == run(clean, case), "isolated CP output differs")
    reference = json.loads(ref.read_text())
    sources = {p.relative_to(case).as_posix(): digest(p) for p in sorted(case.rglob("*.py"))}
    details = dict(scope="independent" if stem == "fields" else "isolated-views", entry=stem,
                   mode=args.mode, methods=len(reference["cp_witnesses"]), sources=sources,
                   archive_sha256=digest(args.archive), cp_sha256=digest(Path(sys.executable)))
    # 冻结并销毁基线源码。构建和运行时均不能看到这份解包的完整原包。
    shutil.rmtree(whole)
    if args.mode == "cp":
        record(args.evidence, stem, expected, reference, details)
        return
    cli = args.cli.resolve()
    details["cli_sha256"] = digest(cli)
    events = base / (stem + ".jsonl")
    loader = None
    if args.mode == "jit":
        output = run([cli, "--native", "run", case / entry.name], case,
                     dict(os.environ, RYUPY_TEST_CIL_ENTRIES=str(events)))
        managed = case / "__pycache__" / stem / "internal" / (stem + ".dll")
        managed_bytes = read_managed(managed, stem, case, details)
    else:
        sys.path.insert(0, str(HERE.parents[1]))
        from benchlib.artifact import verified_native
        build = case / "build"
        _, stderr = run([cli, "--native", "build", case / entry.name, "--onefile", "-o", build], case,
                        timeout=3600)
        binary = verified_native(build, SimpleNamespace(name=stem), stderr, mode="onefile")
        managed, = [Path(line.split("：", 1)[1]) for line in stderr.decode().splitlines()
                    if line.startswith("CIL 中间产物：")]
        managed_bytes = read_managed(managed, stem, build, details)
        dist = build / (stem + ".dist")
        require(dist.is_dir() and not dist.is_symlink() and not any(
            p.is_symlink() or p.name.lower().startswith(("libpython", "cpython-provider", "ryupy.cpython"))
            or p.suffix.lower() in (".py", ".pyc") for p in dist.rglob("*")), "invalid or Python-backed dist")
        moved = base / ("目录 " + stem)
        target = base / ("搬迁 " + stem)
        shutil.copytree(dist, moved)
        shutil.copy2(binary, target)
        shutil.rmtree(case)
        require(not case.exists() and not whole.exists(), "sources or build still present")
        env = {"PATH": "", "HOME": str(base), "TMPDIR": str(base), "LC_ALL": "C.UTF-8"}
        application = moved / stem
        directory_events = base / "directory.jsonl"
        result = run([application], moved, dict(env, RYUPY_TEST_CIL_ENTRIES=str(directory_events)))
        require(result == expected, ("standalone", expected, result))
        directory_trace = VIEWS["verify_clean_loader"](application, expected, True) if args.check_loader else None
        record(args.evidence, stem + "-standalone", expected, reference,
               dict(details, mode="standalone", binary_sha256=digest(application)), directory_events,
               loader=directory_trace)
        shutil.rmtree(moved)
        details["onefile_sha256"] = digest(target)
        output = run([target], base, dict(env, RYUPY_TEST_CIL_ENTRIES=str(events)))
        if args.check_loader:
            loader = VIEWS["verify_clean_loader"](target, expected)
    require(expected == output, ("output differs from full CP reference", expected, output))
    record(args.evidence, stem, expected, reference, details, events, managed_bytes, loader)


def read_managed(path, stem, root, details):
    require(path.name == stem + ".dll" and path.is_file() and not path.is_symlink()
            and path.resolve().is_relative_to(root.resolve()), path)
    runtime = path.parent / "RyuPy.Runtime.dll"
    require(runtime.is_file() and not runtime.is_symlink(), runtime)
    details.update(pe_sha256=digest(path), runtime_sha256=digest(runtime))
    return path.read_bytes()


def reject_late_setter(base, cli):
    # CP 支持动态安装，数组实例暂不支持；明确拒绝不计为兼容，不得忽略回调并写回旧槽。
    case = base / "late"
    case.mkdir()
    entry = case / "late_setter.py"
    shutil.copyfile(HERE / entry.name, entry)
    expected, errors = run([sys.executable, "-IBS", entry], case)
    require(not errors and expected.strip() == b"2 3", "invalid CP late setter control")
    result = subprocess.run([cli, "--native", "run", entry], cwd=case, capture_output=True, timeout=300)
    require(result.returncode != 0 and not result.stdout
            and b"NotImplementedError: late setter descriptor requires a guarded instance layout" in result.stderr,
            ("expected explicit layout rejection", result.returncode, result.stderr[-500:]))
    print(json.dumps(dict(scope="rejected-unsupported", entry=entry.stem)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", type=Path, nargs=3, help=argparse.SUPPRESS)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--mode", choices=("cp", "jit", "onefile"), default="jit")
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--check-loader", action="store_true")
    args = parser.parse_args()
    require(sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13)
            and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode, "use CPython 3.12.13 -IBS")
    if args.profile:
        profile(*args.profile)
        return
    require(args.archive and (args.mode == "cp" or args.cli), "provide --archive, --cli")
    require(not args.evidence or not args.evidence.exists(), "evidence already exists")
    require(not args.check_loader or args.mode == "onefile" and sys.platform == "linux", "loader needs glibc OneFile")
    for stem in ("fields", "graph_entry", "edge_entry"):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            whole = base / "full"
            TOOLS["unpack"]("networkx", args.archive, whole)
            check(base, whole, stem, args)
    if args.mode == "jit":
        with tempfile.TemporaryDirectory() as directory:
            reject_late_setter(Path(directory), args.cli.resolve())


if __name__ == "__main__":
    main()
