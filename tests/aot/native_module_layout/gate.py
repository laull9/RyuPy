"""Class-layout differential; not a claim about importing NetworkX or a loader."""
import argparse
import ast
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tarfile

HERE = Path(__file__).resolve().parent
TOOLS = runpy.run_path(str(HERE.parent / "ordinary_mi/view_gate.py"))
require, run = TOOLS["require"], TOOLS["run"]
SOURCE = "b58c4fd77b59de9f3e421fbe31ecb865766a4215a04006c8ef1601651ac1cf0d"


def stage(root, archive):
    lock = (HERE.parents[1] / "projects/lock.tsv").read_text().splitlines()
    record, = [line.split("\t") for line in lock if line.startswith("networkx\t")]
    require(record[1] == "3.3" and sha256(archive.read_bytes()).hexdigest() == record[3], "archive")
    with tarfile.open(archive) as package:
        raw = package.extractfile("networkx-3.3/networkx/lazy_imports.py").read()
    require(sha256(raw).hexdigest() == SOURCE, "source")
    (root / "lazy_imports.py").write_bytes(raw)
    shutil.copyfile(HERE / "module_layout.py", root / "module_layout.py")


def oracle(entry):
    # 使用 CPython 原始 co_qualname、首行和调用次数；不把类体、导入模块冒充函数。
    profile = """
import json, runpy, sys
from collections import Counter
from pathlib import Path
calls = Counter()
entry = Path(sys.argv[1])
sources = {str(entry): "__main__", str(entry.with_name("lazy_imports.py")): "lazy_imports"}
def trace(frame, event, arg):
    code = frame.f_code
    if event == "call" and code.co_filename in sources and code.co_flags & 1:
        calls[sources[code.co_filename], code.co_qualname, code.co_firstlineno] += 1
sys.path.insert(0, str(entry.parent))
sys.setprofile(trace)
runpy.run_path(str(entry), run_name="__main__")
sys.setprofile(None)
Path("profile.json").write_text(json.dumps([[*k, v] for k, v in calls.items()]))
"""
    clean = "import sys,runpy; sys.path.insert(0,'.'); runpy.run_path(sys.argv[1],run_name='__main__')"
    cmd = [sys.executable, "-IBS", "-c"]
    expected = run(cmd + [clean, entry], entry.parent)
    require(run(cmd + [profile, entry], entry.parent) == expected and not expected[1], "CP profile")
    rows = json.loads((entry.parent / "profile.json").read_text())
    witnesses = []
    for module, qualname, first, calls in rows:
        path = entry if module == "__main__" else entry.with_name("lazy_imports.py")
        fn, = [node for node in ast.walk(ast.parse(path.read_bytes())) if isinstance(node, ast.FunctionDef)
               and min([node.lineno] + [d.lineno for d in node.decorator_list]) == first]
        require(fn.name == qualname.rsplit(".", 1)[-1] and calls > 0, qualname)
        witnesses.append(dict(module=module, file=path.name, qualname=qualname, first_line=first,
                              definition=fn.lineno, end=fn.end_lineno, calls=calls))
    counts = {(m, q): n for m, q, _, n in rows}
    require(len(rows) == 16 and sum(counts.values()) == 83, counts)
    require(counts["lazy_imports", "DelayedImportErrorModule.__init__"] == 1
            and counts["lazy_imports", "DelayedImportErrorModule.__getattr__"] == 3
            and counts["__main__", "Local.__init__"] == 52
            and counts["__main__", "__Owner.make.<locals>.callback"] == 3, counts)
    return expected, dict(source_sha256=SOURCE, cp_modules=["__main__", "lazy_imports"], cp_witnesses=witnesses)


def receipts(path, stem, reference):
    result = TOOLS["receipts"](path, stem, reference)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    require(result["cil_unknown"] == 0 and len(rows) == result["cil_witness_entries"] + 2, result)
    return result


def audit_pe(path, stem, root):
    return dict(managed_sha256=sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--mode", choices=("cp", "jit", "onefile"), default="cp")
    parser.add_argument("--check-loader", action="store_true")
    parser.add_argument("--instrumented", action="store_true", help="separate JIT-only call attribution")
    parser.add_argument("--evidence", type=Path, required=True)
    options = parser.parse_args()
    require(sys.version_info[:3] == (3, 12, 13), sys.version)
    require(options.mode == "cp" or options.cli, "need CLI")
    require(not options.instrumented or options.mode == "jit", "only JIT can be an attribution run")
    require(options.check_loader == (options.mode == "onefile"), "both relocated products require loader checks")
    require("RYUPY_RUNTIME_DIR" not in os.environ, "embedded runtime only")
    options.evidence.mkdir(parents=True)
    TOOLS["case"](options.mode, options.cli.resolve() if options.cli else None, options.archive.resolve(),
                  "module_layout", options.evidence.resolve(), options.check_loader, stage=stage,
                  oracle=oracle, receipts=receipts, audit_pe=audit_pe, record_calls=options.instrumented)
