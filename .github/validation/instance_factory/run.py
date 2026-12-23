"""Explicit ModuleFile only. No tracing hooks, source edits or fake imports."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import traceback


CLI, RUNTIME, E, CP = map(lambda x: Path(x).resolve(strict=True), sys.argv[1:])
SUITE = Path("tests/aot/instance_coroutine_contract").resolve()
BASE = {p.name: p.read_bytes() for p in SUITE.glob("*.py") if p.name != "check.py"}
BASE["pause.py"] = (SUITE.parent / "coroutine_super/pause.py").read_bytes()
DOTNET = Path(shutil.which("dotnet")).resolve().parent
results = {}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def command(log, stage, args, cwd, env=None, timeout=120):
    (log / "stage").write_text(stage)
    with (log / (stage + ".out")).open("wb") as out, (log / (stage + ".err")).open("wb") as err:
        p = subprocess.run(args, cwd=cwd, env=env, stdout=out, stderr=err, timeout=timeout)
    (log / (stage + ".json")).write_text(json.dumps({
        "command": [str(x) for x in args], "rc": p.returncode,
        "stdout_sha256": sha(log / (stage + ".out")),
        "stderr_sha256": sha(log / (stage + ".err")),
    }, indent=2))
    return p.returncode


def attempt(name, function, *args):
    log = E / name
    log.mkdir()
    (log / "stage").write_text("input")
    try:
        with tempfile.TemporaryDirectory(prefix="factory-") as tmp:
            folder = Path(tmp)
            src = folder / "source"
            src.mkdir()
            function(folder, src, log, *args)
        results[name] = "PASS"
    except Exception:
        (log / "reason").write_text(traceback.format_exc())
        results[name] = "FAIL:" + (log / "stage").read_text()
        traceback.print_exc()
    print(name, results[name], flush=True)
    (E / "cases.json").write_text(json.dumps(results, indent=2))


def populate(src, files, log):
    for name, data in files.items():
        path = src / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (log / "inputs.json").write_text(json.dumps({n: sha(src / n) for n in files}, indent=2))


def clean(root):
    banned = {".py", ".pyc", ".pyo", ".pyz", ".pyd"}
    for item in root.rglob("*"):
        name = item.name.lower()
        require(not item.is_symlink() and item.suffix.lower() not in banned and
                "libpython" not in name and "cpython" not in name, "foreign payload: " + name)


def report(log, tree, stem, selected, names):
    internal = tree / "internal"
    layout = json.loads((internal / ".ryupy-layout.json").read_bytes())
    require(layout == {"schema_version": 1, "kind": "ryupy-application-layout",
                       "payload_mode": "canonical-v1", "entry": stem, "entry_kind": "apphost"},
            "wrong public launch layout")
    require(sorted(x.name for x in tree.iterdir()) == sorted(["internal", stem]), "loose root")
    report = shutil.copyfile(internal / "module-environment.json", log / "modules.json")
    rows = json.loads(report.read_bytes())["modules"]
    require(sorted(m["module"] for m in rows) == sorted(names) and all(m["compiled"] for m in rows),
            "wrong compiled graph")
    owned = [m for m in rows if m["execution"] == "InstanceGlobals"]
    require([m["module"] for m in owned] == [selected], "wrong instance source")
    m = owned[0]
    require(m["reason"] == "explicit-instance" and m["ordinary_name_handlers"]
            and m["relative_from_import"] and m["hard"] and not m["candidate"]
            and not m["catalog_authenticated"] and not m.get("provider_namespace")
            and not m.get("direct_globals") and not m.get("package_globals")
            and not m.get("resource_discovery"), "wrong owner or role")
    require(sha(internal / "RyuPy.Runtime.dll") == sha(RUNTIME), "wrong Runtime")
    (log / "product.json").write_text(json.dumps({
        "apphost": sha(tree / stem), "managed": sha(internal / (stem + ".dll")),
        "runtime": sha(internal / "RyuPy.Runtime.dll"),
    }, indent=2))


def layers(log, launcher, work, onefile):
    """glibc launch records, not a general proof of frame ownership."""
    programs = {}
    for trace in sorted(log.glob("loader.*")):
        data = trace.read_bytes()
        require(b"libpython" not in data.lower(), "unexpected libpython dependency")
        pid = trace.suffix[1:]
        require(pid.isdecimal(), "wrong loader stream")
        paths = []
        for raw in data.splitlines():
            owner, _, message = raw.strip().partition(b":")
            for key in [b"initialize program: ", b"transferring control: "]:
                if message.strip().startswith(key):
                    require(owner == pid.encode(), "loader PID mismatch")
                    paths.append((key, os.fsdecode(message.strip()[len(key):])))
        require(len(paths) == 2 and paths[0][0] == b"initialize program: "
                and paths[1][0] == b"transferring control: " and paths[0][1] == paths[1][1],
                "missing or ambiguous program launch")
        programs[pid] = paths[0][1]
    (log / "launches.json").write_text(json.dumps(programs, ensure_ascii=False))
    public = [pid for pid, name in programs.items() if name == str(launcher)]
    require(len(public) == 1 and len(programs) == (2 if onefile else 1), "wrong process count")
    if onefile:
        child = Path(next(name for pid, name in programs.items() if pid != public[0]))
        require(child.parent.parent == work and child.parent.name.startswith("ryupy-onefile-")
                and child.name == launcher.name and not child.parent.exists(),
                "wrong inner program or extractor failed to clean up")


def positive(root, src, log, case, mode):
    stem, selected, files = case, "subject", BASE
    if case == "orders":
        stem, selected = "main", "orders"
        files = {"orders.py": b"rate = 5\nasync def price(q, scale=rate):\n    return q * scale\n",
                 "main.py": b"import orders\nx = orders.price(3)\ntry:\n    x.send(None)\nexcept StopIteration as e:\n    print(e.value)\n"}
    if case == "import":
        stem = "main"
        files = {**BASE, "main.py": b"import subject\nprint(subject.generation, subject.state)\n"}
    populate(src, files, log)
    if case in ("main", "retry"):
        oracle = (E / "oracle" / ("cp-" + stem + ".py.out")).read_bytes()
    else:
        require(command(log, "oracle", [CP, "-BS", stem + ".py"], src, {"LC_ALL": "C.UTF-8"}) == 0,
                "secondary oracle failed")
        oracle = (log / "oracle.out").read_bytes()
        require(oracle == (b"15\n" if case == "orders" else b"1 100\n")
                and not (log / "oracle.err").stat().st_size, "secondary oracle drift")
    names = ["__main__", selected]
    if case != "orders":
        names += ["keeper", "pause"]
    if case == "retry":
        names.append("main")
    out = root / "output"
    args = [CLI, "--native", "build", stem + ".py", "--instance-module", selected, "-o", out]
    if mode == "jit":
        args.append("--diagnostic-stages")
    else:
        resources = src / "resources.json"
        resources.write_text(json.dumps({"schema_version": 1,
            "modules": [{"module": name, "files": []} for name in names[1:]]}))
        shutil.copy2(resources, log)
        args += ["--resources", resources, "--onefile" if mode == "onefile" else "--aot"]
    require(command(log, "build", args, src, timeout=1000) == 0, "native compilation failed")
    (log / "stage").write_text("artifact")
    require(all((src / k).read_bytes() == v for k, v in files.items()), "fixture changed")
    tree = out if mode == "jit" else out / (stem + "." + mode)
    if mode == "jit":
        report(log, tree, stem, selected, names)
    elif mode == "dist":
        summary = shutil.copyfile(tree / "internal/ryupy-artifact.json", log / "manifest.json")
        m = json.loads(summary.read_bytes())
        require(m["kind"] == "ryupy-native-aot-artifact"
                and m["application_layout"]["marker"] == "internal/.ryupy-layout.json"
                and sorted(x["name"] for x in m["modules"]) == sorted(names)
                and [x["name"] for x in m["modules"] if x["environment_reason"] == "explicit-instance"]
                == [selected], "wrong AOT registrations")
    else:
        # This is the specific legacy-layout input to the OneFile packer, not a second
        # independently relocated standard layout. Never infer inner ownership from the shell.
        inner = out / (stem + ".dist")
        clean(inner)
        manifests = list(inner.rglob("ryupy-artifact.json"))
        require(len(manifests) == 1, "ambiguous input manifest")
        meta = json.loads(shutil.copyfile(manifests[0], log / "inner-input.json").read_bytes())
        require(meta["kind"] == "ryupy-native-aot-artifact" and
                sorted(x["name"] for x in meta["modules"]) == sorted(names) and
                [x["name"] for x in meta["modules"] if x["environment_reason"] == "explicit-instance"]
                == [selected], "wrong OneFile input registrations")
        (log / "inner-input.sha256").write_text(sha(inner / stem))
    moved = root / "无源码 迁移"
    tree.rename(moved)
    shutil.rmtree(src)
    if out.exists():
        shutil.rmtree(out)
    work = root / "run"
    work.mkdir()
    clean(moved)
    launcher = moved / stem
    (log / "launcher.sha256").write_text(sha(launcher))
    if mode != "jit":
        require(command(log, "elf", ["readelf", "-d", launcher], work) == 0
                and b"libpython" not in (log / "elf.out").read_bytes().lower(), "bad ELF")
    env = {"PATH": "/missing", "PYTHONHOME": "/missing", "PYTHONPATH": "/missing",
           "LC_ALL": "C.UTF-8", "HOME": str(work), "TMPDIR": str(work), "LD_DEBUG": "libs",
           "LD_DEBUG_OUTPUT": str(log / "loader")}
    if mode == "jit":
        env["DOTNET_ROOT"] = str(DOTNET)
    require(command(log, "execute", [launcher], work, env, 35) == 0, "launcher failed")
    (log / "stage").write_text("loader")
    layers(log, launcher, work, mode == "onefile")
    (log / "stage").write_text("output")
    require(not (log / "execute.err").stat().st_size and
            (log / "execute.out").read_bytes() == oracle, "different behavior")


def deny(root, src, log, case, code, aot):
    args = [CLI, "--native"]
    selected = "__main__" if case == "entry" else "orders"
    files = {"main.py": b"import orders\n", "orders.py": code.encode()}
    if case == "entry":
        files = {"main.py": code.encode()}
    if case == "package":
        files["orders/__init__.py"] = files.pop("orders.py")
    populate(src, files, log)
    if aot:
        (src / "resources.json").write_text('{"schema_version":1,"modules":[{"module":"orders","files":[]}]}')
        args += ["build", "main.py", "--resources", "resources.json", "--aot"]
    else:
        args += ["main.py", "--mode", "jit"]
    out = root / "negative"
    args += ["--instance-module", selected, "-o", out]
    rc = command(log, "reject", args, src)
    err = (log / "reject.err").read_text()
    wanted = "只允许普通 ModuleFile，不能选择入口" if aot and case in ("entry", "package") else "实例模块首切暂不支持异步函数"
    require(rc == 1 and any("[E0100]" in line and wanted in line for line in err.splitlines()),
            "wrong rejection")
    require(not out.is_file() and not any(x.is_file() and
            (x.suffix.lower() == ".dll" or os.access(x, os.X_OK) or x.name == "ryupy-artifact.json")
            for x in out.rglob("*")), "rejected source emitted product")


for name in ["orders", "import", "main", "retry"]:
    attempt(name + "-jit", positive, name, "jit")
direct = "async def t(): return 1\n"
for name, code in {
    "entry": direct, "package": direct, "shadow": direct + "if False: t = None\n",
    "nested": "def outer():\n    async def t(): return 1\n",
    "else": "if False: pass\nelse:\n    async def t(): return 1\n",
    "generator": "async def t(): yield 1\n",
    "decorated": "@identity\n" + direct,
}.items():
    for aot in (False, True):
        attempt(name + ("-aot" if aot else "-jit"), deny, name, code, aot)
require(len(results) == 18 and set(results.values()) == {"PASS"}, "JIT or refusal contract failed")
for mode in ("dist", "onefile"):
    attempt("retry-" + mode, positive, "retry", mode)
require(len(results) == 20 and set(results.values()) == {"PASS"}, "relocated AOT failed")
