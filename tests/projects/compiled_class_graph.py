# 原版项目的 CPython 冷类图与业务执行见证。可与专用 CilEntryProbe 的首行记录交叉核对；
# 缺少帧、内联、未知来源、同名异定义都不能推断为已编译。不是完整闭包或性能准入门。
import argparse
import ast
import collections
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile


HERE = Path(__file__).resolve().parent
# 仅作为正面业务见证。绝不以包名选择产品路径或授权 CPython 帧。
WITNESSES = {
    "click": {
        "click.core": ["BaseCommand.main", "Command.invoke", "Context.invoke"],
        "click.utils": ["echo"],
    },
    "networkx": {
        "networkx.classes.graph": ["Graph.add_edge"],
        "networkx.algorithms.shortest_paths.generic": ["shortest_path"],
        "networkx.algorithms.shortest_paths.unweighted": ["_bidirectional_pred_succ"],
        "networkx.utils.configs": ["Config.__init_subclass__", "NetworkXConfig._check_config"],
    },
}


# 未改写 sdist 中的类体。类体在 CIL 中可能内嵌于模块，不得拿模块首行充当类体执行。
CLASS_BODIES = {
    "click": {"click._compat": ["_NonClosingTextIOWrapper"], "click.types": ["IntRange", "FloatRange"]},
    "networkx": {"networkx.classes.coreviews": ["AtlasView"],
                 "networkx.classes.reportviews": ["NodeView", "OutEdgeView"],
                 "networkx.utils.configs": ["Config", "NetworkXConfig"]},
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unpack(project, archive, directory):
    row, = [line.split("\t") for line in (HERE / "lock.tsv").read_text().splitlines()
            if line.startswith(project + "\t")]
    require(digest(archive.read_bytes()) == row[3], "sdist SHA256 mismatch")
    prefix = f"{row[0]}-{row[1]}/" + ("src/" if project == "click" else "")
    with tarfile.open(archive) as source:
        for member in source:
            if not member.name.startswith(prefix + project + "/") or member.isdir():
                continue
            target = directory / member.name[len(prefix):]
            require(member.isfile() and target.resolve().is_relative_to(directory), member.name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(source.extractfile(member).read())
    require((directory / project / "__init__.py").is_file(), "no package root")


def class_controls(project):
    if project == "click":
        from click.types import IntRange, FloatRange
        from click._compat import _NonClosingTextIOWrapper
        from io import TextIOWrapper
        require(_NonClosingTextIOWrapper.__base__ is TextIOWrapper, "native IO base replaced")
        classes = [IntRange, FloatRange, _NonClosingTextIOWrapper]
    else:
        from networkx.classes.reportviews import NodeView, OutEdgeView, MultiEdgeView
        from networkx.utils.configs import Config, NetworkXConfig, config
        from collections.abc import Mapping, Set
        classes = [NodeView, OutEdgeView, MultiEdgeView]
        require(NodeView.__eq__ is Mapping.__eq__ and OutEdgeView.__eq__ is Set.__eq__, "base order")
        require(type(config)._orig_class is NetworkXConfig and not isinstance(config, NetworkXConfig),
                "slot replacement is not a subtype of the original")
        for strict in (True, False):
            log = []

            class Check(Config, strict=strict):
                x: int

                def _check_config(self, key, value):
                    log.append((key, value))

            value = Check(x=4)
            require((type(value) is Check) == (not strict) and (isinstance(value, Check) == (not strict))
                    and type(value)._orig_class is Check and log == [("x", 4)] * (1 if strict else 2),
                    "decorator replacement or initialization changed")
    return {cls.__name__: [base.__module__ + "." + base.__qualname__ for base in cls.__mro__]
            for cls in classes}


def profile(project, entry, root, output):
    sys.path.insert(0, str(root))
    calls = collections.Counter()
    modules = set()
    classes = []
    files = {}

    def record(frame, event, _):
        if event != "call":
            return
        module = frame.f_globals.get("__name__")
        if not isinstance(module, str) or not (module == project or module.startswith(project + ".")):
            return
        code = frame.f_code
        if code.co_name == "<module>" and Path(code.co_filename).is_relative_to(root):
            modules.add(module)
        if code.co_qualname in CLASS_BODIES[project].get(module, ()):
            classes.append((module, code.co_qualname, code.co_firstlineno, code.co_filename))
        if code.co_qualname in WITNESSES[project].get(module, ()):
            key = (module, code.co_qualname, code.co_firstlineno)
            files[key] = code.co_filename
            calls[key] += 1

    sys.setprofile(record)
    try:
        runpy.run_path(str(entry), run_name="__main__")
    finally:
        sys.setprofile(None)
    rows = []
    for (module, name, line), count in sorted(calls.items()):
        file = Path(files[module, name, line]).resolve()
        require(file == root.joinpath(*module.split(".")).with_suffix(".py"), "wrong source")
        source = file.read_bytes()
        tree = ast.parse(source)
        fn, = [f for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
               and f.name == name.split(".")[-1] and min([f.lineno] + [d.lineno for d in f.decorator_list]) == line]
        rows.append(dict(module=module, qualname=name, first_line=line, definition=fn.lineno,
                         end=fn.end_lineno, calls=count, file=file.relative_to(root).as_posix(),
                         sha256=digest(source)))
    require(len(rows) == sum(map(len, WITNESSES[project].values())), "missing business calls")
    class_rows = []
    for module, name, line, filename in classes:
        path = root.joinpath(*module.split(".")).with_suffix(".py")
        require(path == Path(filename).resolve(), "wrong class source")
        source = path.read_bytes()
        cls, = [node for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == name]
        begin = min([cls.lineno] + [d.lineno for d in cls.decorator_list])
        require(begin == line, "class first line mismatch")
        region = b"".join(source.splitlines(keepends=True)[begin - 1:cls.end_lineno])
        class_rows.append(dict(module=module, qualname=name, first_line=begin,
                               end=cls.end_lineno, sha256=digest(region)))
    require({(r["module"], r["qualname"]) for r in class_rows} ==
            {(m, q) for m, names in CLASS_BODIES[project].items() for q in names}, "missing class body")
    # 补充控制在停止 profile 后才执行，不能把测试主动调用混入原项目计数。
    output.write_text(json.dumps(dict(cp_modules=sorted(modules), cp_witnesses=rows,
                                     cp_class_bodies=class_rows, cp_class_controls=class_controls(project))))


def compare(reference, events):
    unknown = 0
    modules = set()
    counts = collections.Counter()
    for event in events:
        kind = event["kind"]
        if kind == "unknown":
            unknown += 1
            continue
        require(kind in ("module", "function") and type(event["statement"]) is int and
                event["statement"] > 0 and type(event["first_line"]) is int, "invalid CIL row")
        if kind == "module":
            modules.add(event["module"])
            continue
        key = event["module"], event["qualname"]
        for row in reference["cp_witnesses"]:
            if key != (row["module"], row["qualname"]):
                continue
            file = event["file"].replace("\\", "/")
            require((file in {row["file"], Path(row["file"]).name} or file.endswith("/" + row["file"]))
                    and event["first_line"] in {row["first_line"], row["definition"]}
                    and row["definition"] <= event["statement"] <= row["end"], f"source mismatch: {key}")
            counts[key] += 1
    missing = []
    for row in reference["cp_witnesses"]:
        key = row["module"], row["qualname"]
        if counts[key] != row["calls"] or row["module"] not in modules:
            missing.append([*key, row["calls"], counts[key]])
    require(not missing, f"missing CIL module or unequal CP/CIL calls: {missing}")
    return dict(cil_witness_entries=sum(counts.values()), cil_unknown=unknown,
                cp_modules_without_cil_statement=sorted(set(reference["cp_modules"]) - modules))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", choices=WITNESSES)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--cil-events", type=Path)
    parser.add_argument("--child", nargs=2, type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    require(sys.version_info[:3] == (3, 12, 13) and sys.flags.isolated and sys.flags.no_site
            and sys.dont_write_bytecode, "use CPython 3.12.13 -IBS")
    entry = HERE / "entries" / (args.project + "_sample.py")
    if args.child:
        profile(args.project, entry, *args.child)
        return
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        unpack(args.project, args.archive, root)
        out = root / "profile.json"
        cmd = [sys.executable, "-IBS"]
        clean = subprocess.run([*cmd, "-c", "import sys,runpy; sys.path.insert(0,sys.argv[1]); "
                                "runpy.run_path(sys.argv[2],run_name='__main__')", root, entry],
                               capture_output=True, cwd=root, check=True, timeout=90)
        traced = subprocess.run([*cmd, Path(__file__).resolve(), args.project, args.archive.resolve(),
                                 "--child", root, out], capture_output=True, cwd=root, check=True, timeout=90)
        require((clean.stdout, clean.stderr) == (traced.stdout, traced.stderr), "instrumentation changed output")
        report = json.loads(out.read_text())
        report.update(entry_sha256=digest(entry.read_bytes()), stdout_sha256=digest(clean.stdout),
                      stderr_sha256=digest(clean.stderr), mode="cpython-reference-only")
        if args.cil_events:
            events = (json.loads(line) for line in args.cil_events.read_text().splitlines())
            report.update(compare(report, events), mode="cil-selected-statements-only")
        print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
