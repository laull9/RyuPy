# 实验性四模块菱形和普通槽；CP 以完整原包对照缩小导入面，CIL 只证明下列原文件。
# 空 convert 和简化包入口不代表 NetworkX、Config 或最短路已可编译。
import argparse
import ast
from collections import Counter
import dis
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
gate = runpy.run_path(str(HERE / "view_gate.py"))
run, require = gate["run"], gate["require"]
graph = runpy.run_path(str(HERE.parents[1] / "projects/compiled_class_graph.py"))
MODULES = {"networkx.classes." + name for name in
           ("coreviews", "reportviews", "graph", "digraph", "multigraph", "multidigraph")}


def stage(root, archive):
    # 不修改上游文件。唯一两个空模块、新的包入口明确分列，入口只含原 _clear_cache 与异常导入。
    full = root.parent / "reference-package"
    graph["unpack"]("networkx", archive, full)
    for module in sorted(MODULES | {"networkx.exception"}):
        path = Path(*module.split(".")).with_suffix(".py")
        (root / path.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(full / path, root / path)
    misc = (full / "networkx/utils/misc.py").read_text()
    fn, = [f for f in ast.parse(misc).body if isinstance(f, ast.FunctionDef) and f.name == "_clear_cache"]
    code = ast.get_source_segment(misc, fn)
    (root / "networkx/__init__.py").write_text(code + "\nfrom networkx.exception import NetworkXError\n")
    (root / "networkx/classes/__init__.py").touch()
    (root / "networkx/convert.py").touch()
    shutil.copyfile(HERE / "multi_entry.py", root / "multi_entry.py")


def profile(root, entry, path):
    calls = Counter()
    yields = Counter()
    stops = Counter()
    modules = set()

    def record(frame, event, arg):
        if event not in ("call", "return"):
            return
        module = frame.f_globals.get("__name__")
        if module not in MODULES:
            return
        code = frame.f_code
        key = (module, code.co_qualname, code.co_firstlineno)
        require(Path(code.co_filename) == root.joinpath(*module.split(".")).with_suffix(".py"), key)
        if event == "call" and code.co_name == "<module>":
            modules.add(module)
        if code.co_qualname.count(".") != 1 or "<" in code.co_qualname:
            return
        if event == "call":
            calls[key] += 1
        elif code.co_flags & 0x20:  # CO_GENERATOR；终止恢复不一定到达下一条 SetLine
            op = dis.opname[code.co_code[frame.f_lasti]]
            if op == "YIELD_VALUE":
                yields[key] += 1
            else:
                require(op in ("RETURN_VALUE", "RETURN_CONST"), op)
                stops[key] += 1

    sys.path.insert(0, str(root))
    sys.setprofile(record)
    try:
        runpy.run_path(str(entry), run_name="__main__")
    finally:
        sys.setprofile(None)
    require(modules == MODULES, modules)
    rows, generators = [], []
    for key, count in sorted(calls.items()):
        module, name, line = key
        owner, method = name.split(".")
        file = Path(*module.split(".")).with_suffix(".py")
        tree = ast.parse((root / file).read_bytes())
        cls, = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == owner]
        fn, = [f for f in cls.body if isinstance(f, ast.FunctionDef) and f.name == method]
        require(line == min([fn.lineno, *[d.lineno for d in fn.decorator_list]]), key)
        row = dict(module=module, qualname=name, file=str(file), first_line=line,
                   definition=fn.lineno, end=fn.end_lineno, calls=count)
        if key in yields:
            require(yields[key] + stops[key] == count and stops[key] > 0, key)
            generators.append(dict(row, yields=yields[key], stops=stops[key]))
        else:
            rows.append(row)
    require(len(rows) == 33 and {r["qualname"] for r in generators} ==
            {"InMultiEdgeView.__iter__", "OutMultiEdgeView.__iter__"}, (rows, generators))
    path.write_text(json.dumps(dict(cp_modules=sorted(modules | {"__main__"}), cp_witnesses=rows,
                                    cp_generator_resumes=generators)))


def oracle(entry):
    root = entry.parent
    full = root.parent / "reference-package"
    cmd = [sys.executable, "-IBS"]
    clean = run(cmd + ["-c", "import sys,runpy; sys.path.insert(0,sys.argv[1]);"
                       "runpy.run_path(sys.argv[2],run_name='__main__')", full, entry], root)
    refs = []
    for source in (full, root):
        path = root.parent / (source.name + ".json")
        require(run(cmd + [__file__, "--profile", source, entry, path], root) == clean, "CP output drift")
        refs.append(json.loads(path.read_bytes()))
    require(refs[0] == refs[1], "method trace drift vs full CP package")
    refs[0]["input_sha256"] = {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
                                  for p in sorted(root.rglob("*.py"))}
    shutil.rmtree(full)
    return clean, refs[0]


def receipts(path, stem, reference):
    result = gate["receipts"](path, stem, reference)
    events = [json.loads(line) for line in path.read_text().splitlines()]
    # 生成器保留原始 CP calls/yield/stop。只为这两处逐条 yield 循环验证有语句的恢复；
    # 不把末次无语句返回伪称为额外 CIL 调用，不把匿名推导式记入任何已证明方法。
    counts = {}
    for row in reference["cp_generator_resumes"]:
        seen = [e for e in events if e["kind"] == "function" and e["module"] == row["module"]
                and e["qualname"] == row["qualname"]]
        require(len(seen) == row["yields"] and all(
            Path(e["file"]).name == Path(row["file"]).name and e["first_line"] == row["definition"]
            and row["definition"] <= e["statement"] <= row["end"] for e in seen), (row, seen))
        counts[row["qualname"]] = len(seen)
    return dict(result, generator_statement_activations=counts)


def audit_pe(path, stem, root):
    require(path.resolve().is_relative_to(root.resolve()) and not path.is_symlink()
            and path.name == stem + ".dll", path)
    decoder = HERE.parents[1] / "validation/source_provenance/ci/read_pe_decoder.py"
    raw, _ = run([sys.executable, "-IBS", decoder, path, "new", stem], root)
    data = json.loads(raw)
    require(data["sha256"] == sha256(path.read_bytes()).hexdigest(), "PE mismatch")
    counts = {}
    for method in data["methods"]:
        if not method["body"]:
            continue
        for ins in method["body"]["instructions"]:
            target = ins.get("target")
            if not target:
                continue
            name = target["name"]
            require(name != "PrepareOrdinaryMiClass", "unverified C3")
            if name not in ("PrepareSiblingClass", "PrepareNativeViewClass"):
                continue
            key = method["method"]["name"]
            require(key.endswith("___module_main") and target["owner"] == "RyuPy.Runtime.PyOps"
                    and target["signature_hex"] == "00031c0e1d1c0e", (key, target))
            sites = counts.setdefault(key, [0, 0])
            sites[name == "PrepareNativeViewClass"] += 1
    require(sorted(counts.values()) == sorted([[0, 11], [2, 8]] + [[1, 0]] * 4), counts)
    return dict(managed_sha256=data["sha256"], class_call_sites=counts)


if __name__ == "__main__":
    if sys.argv[1] == "--profile":
        profile(*map(Path, sys.argv[2:]))
        raise SystemExit
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--mode", choices=("cp", "jit", "onefile"), required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--check-loader", action="store_true")
    args = parser.parse_args()
    require(not args.evidence.exists(), "use a fresh evidence root")
    require(args.mode == "cp" or args.cli, "compiled mode requires CLI")
    require(sys.version_info[:3] == (3, 12, 13) and sys.flags.isolated and sys.flags.no_site
            and sys.flags.dont_write_bytecode, "use CPython 3.12.13 -IBS")
    gate["case"](args.mode, args.cli.resolve() if args.cli else None, args.archive,
                 "multi_entry", args.evidence, args.check_loader, stage=stage, oracle=oracle,
                 audit_pe=audit_pe, receipts=receipts)
