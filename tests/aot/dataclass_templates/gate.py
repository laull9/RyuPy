"""Original configs.py + original backend defaults with an explicitly empty plugin table.
Not a package or shortest-path claim. The CPython reference always uses the full sdist.
"""
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
gate = runpy.run_path(str(HERE.parent / "ordinary_mi/view_gate.py"))
graph = runpy.run_path(str(HERE.parents[1] / "projects/compiled_class_graph.py"))
run, require = gate["run"], gate["require"]
SOURCE = "80d8866061f63ab84cdced6398e8638cc1bac7ca9dc34696635b5bdff93e5834"
CONFIG = "networkx.utils.configs"
FILE = Path("networkx/utils/configs.py")


def stage(root, archive):
    full = root.parent / "reference"
    graph["unpack"]("networkx", archive, full)
    require(sha256((full / FILE).read_bytes()).hexdigest() == SOURCE, "configs.py drift")
    (root / FILE.parent).mkdir(parents=True)
    shutil.copyfile(full / FILE, root / FILE)
    # Empty installed backend catalog, not the plugin discovery/import subsystem.
    defaults = (full / FILE.with_name("backends.py")).read_bytes().splitlines(keepends=True)[261:284]
    (root / FILE.with_name("backends.py")).write_bytes(
        b"import os\nbackends = {}\nbackend_info = {}\n" + b"".join(defaults))
    (root / "networkx/__init__.py").write_text("from .utils import backends\n")
    (root / "networkx/utils/__init__.py").touch()
    shutil.copyfile(HERE / "templates.py", root / "templates.py")


def profile(root, entry, dest):
    counts = Counter()
    targets = {CONFIG: root / FILE, "__main__": entry}

    def record(frame, event, arg):
        code = frame.f_code
        module = frame.f_globals.get("__name__")
        if event != "call" or module not in targets or code.co_qualname.count(".") != 1 or "<" in code.co_qualname:
            return
        require(Path(code.co_filename) == targets[module], code.co_filename)
        counts[(module, code.co_qualname, code.co_firstlineno)] += 1

    sys.path.insert(0, str(root))
    sys.setprofile(record)
    try:
        runpy.run_path(str(entry), run_name="__main__")
    finally:
        sys.setprofile(None)
    rows = []
    for (module, name, line), calls in sorted(counts.items()):
        owner, method = name.split(".")
        tree = ast.parse(targets[module].read_bytes())
        cls, = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == owner]
        fn, = [f for f in cls.body if isinstance(f, ast.FunctionDef) and f.name == method]
        require(line == fn.lineno, name)
        rows.append(dict(module=module, qualname=name, file=str(FILE) if module == CONFIG else entry.name,
                         first_line=line, definition=line, end=fn.end_lineno, calls=calls))
    for module, methods, expected in [(CONFIG, 11, 53), ("__main__", 7, 21)]:
        selected = [r for r in rows if r["module"] == module]
        require(len(selected) == methods and sum(r["calls"] for r in selected) == expected, selected)
    dest.write_text(json.dumps(rows))


def oracle(entry):
    root = entry.parent
    full = root.parent / "reference"
    cmd = [sys.executable, "-IBS"]
    clean = run(cmd + ["-c", "import sys,runpy;sys.path.insert(0,sys.argv[1]);"
                       "runpy.run_path(sys.argv[2],run_name='__main__')", full, entry], root)
    rows = []
    for directory in (full, root):
        dest = root.parent / (directory.name + ".json")
        require(run(cmd + [__file__, "--profile", directory, entry, dest], root) == clean, "CP output drift")
        rows.append(json.loads(dest.read_bytes()))
    require(rows[0] == rows[1], "full CP vs reduced fixture method drift")
    shutil.rmtree(full)
    return clean, dict(source_sha256=SOURCE, cp_modules=[CONFIG, "__main__"], cp_witnesses=rows[0],
                       input_sha256={str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
                                     for p in sorted(root.rglob("*.py"))})


def audit_pe(path, stem, root):
    require(path.resolve().is_relative_to(root.resolve()) and not path.is_symlink()
            and path.name == stem + ".dll", path)
    decoder = HERE.parents[1] / "validation/source_provenance/ci/read_pe_decoder.py"
    raw, _ = run([sys.executable, "-IBS", decoder, path, "new", stem], root)
    image = json.loads(raw)
    require(image["sha256"] == sha256(path.read_bytes()).hexdigest(), "PE mismatch")
    sites = Counter()
    for method in image["methods"]:
        if not method["body"]:
            continue
        for ins in method["body"]["instructions"]:
            target = ins.get("target")
            if not target or target["name"] != "PrepareSiblingClass":
                continue
            key = method["method"]["name"]
            require(key.endswith("___module_main") and target["owner"] == "RyuPy.Runtime.PyOps"
                    and target["signature_hex"] == "00031c0e1d1c0e", (key, target))
            sites[key] += 1
    require(sorted(sites.values()) == [2, 5], sites)
    return dict(managed_sha256=image["sha256"], cold_class_sites=sites)


if __name__ == "__main__":
    if sys.argv[1] == "--profile":
        profile(*map(Path, sys.argv[2:]))
        raise SystemExit
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("--cli", type=Path)
    p.add_argument("--mode", choices=("cp", "jit", "onefile"), required=True)
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--check-loader", action="store_true")
    args = p.parse_args()
    require(not args.evidence.exists() and (args.mode == "cp" or args.cli), "fresh dir + compiled CLI required")
    require(sys.version_info[:3] == (3, 12, 13) and sys.flags.isolated and sys.flags.no_site
            and sys.flags.dont_write_bytecode, "use CPython 3.12.13 -IBS")
    for var in ("NETWORKX_BACKEND_PRIORITY", "NETWORKX_AUTOMATIC_BACKENDS", "NETWORKX_CACHE_CONVERTED_GRAPHS"):
        os.environ.pop(var, None)
    gate["case"](args.mode, args.cli.resolve() if args.cli else None, args.archive,
                 "templates", args.evidence, args.check_loader, stage=stage, oracle=oracle, audit_pe=audit_pe)
