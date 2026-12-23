"""隔离的已生成 CIL 验证，不在源码目录执行 PE，不安装模块提供器。"""
from collections import Counter
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile


HERE = Path(__file__).resolve().parent
SDIST = "ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de"
ENTRY = "24188f49ee6c51fc3fec0e9e0eb295ba5163005fcb9c46f61d9df6bea1667eb9"
LIB = "3c545afc70ea7d93ba58545ec5632b1d877959932f9a4dba09c345b79c261e80"
OUT = Path.cwd()
BIN = OUT / "移动 验证"
KEYS = ["noop", "warm", "cold", "unknown", "click_sample", "wrapped"]


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def check(valid, message):
    if not valid:
        raise ValueError(message)


def extract(archive, src):
    check(sys.version_info[:3] == (3, 12, 13), sys.version)
    check(digest(archive) == SDIST, "Click sdist")
    src.mkdir()
    (src / "click").mkdir()
    with tarfile.open(archive) as tf:
        for obj in tf:
            p = Path(obj.name)
            if obj.isfile() and p.parent == Path("click-8.1.7/src/click") and p.suffix == ".py":
                (src / "click" / p.name).write_bytes(tf.extractfile(obj).read())
    check(len(list((src / "click").glob("*.py"))) == 16, "Click closure")
    shutil.copy(HERE.parent.parent / "projects/entries/click_sample.py", src)
    check(digest(src / "click_sample.py") == ENTRY, "sample digest")
    shutil.copy(HERE / "wrapped.py", src)
    (src / "noop.py").write_text("pass\n")


def prepare(cli, pbs, archive):
    src = OUT / "input"
    extract(archive, src)
    for key, enc in zip(KEYS[1:4], ["utf-8", "cp1252", "no-such-codec-ryupy"]):
        (src / (key + ".py")).write_text(f'''import codecs
try:
    x=codecs.lookup("{enc}")
    print(x.name,codecs.lookup("{enc}") is x)
except LookupError as e:
    print(type(e).__name__,str(e))
''')
    sources = {str(p.relative_to(src)): digest(p) for p in src.rglob("*.py")}
    (OUT / "sources.json").write_text(json.dumps(sources, sort_keys=True))
    BIN.mkdir()
    for key in KEYS:
        oracle = subprocess.run([sys.executable, "-EBS", key + ".py"], cwd=src, capture_output=True, check=True)
        check(not oracle.stderr, key + " CP stderr")
        (OUT / (key + ".expected")).write_bytes(oracle.stdout)
        if key in KEYS[-2:]:
            profile = subprocess.run([sys.executable, "-IBS", HERE / "oracle.py", key], cwd=src,
                                     capture_output=True, check=True)
            check(oracle.stdout == profile.stdout, "profile perturbs CP")
            check(len(oracle.stdout) == (30 if key == "click_sample" else 104), key + " CP length")
            print("CP", key, len(oracle.stdout), sha256(oracle.stdout).hexdigest(), flush=True)
            (OUT / (key + ".cp.methods")).write_bytes(profile.stderr)
        dest = OUT / (key + "-default")
        subprocess.run([cli, key + ".py", "--native", "--mode", "jit", "-o", dest], cwd=src, check=True)
        internal = dest / "internal"
        if key in KEYS[-2:]:
            plan = json.loads((internal / (key + ".source-plan.json")).read_text())["modules"]
            check(all(plan[m]["provider"] == "csharp_runtime" for m in ("io", "typing", "codecs")), "stdlib")
            chosen = [m for m in plan.values() if m["provider"] == "user_source"]
            check(len(chosen) == 16, "compiled closure")
            for m in chosen:
                p = Path(m["source"])
                check(digest(p) == sources[str(p.relative_to(src))], str(p))
        shutil.copy(internal / (key + ".dll"), BIN)
    shutil.rmtree(src)
    for key in KEYS[-2:]:
        baseline = subprocess.run([OUT / (key + "-default") / key], cwd=BIN, capture_output=True)
        check(baseline.returncode == 1 and b'_compat.py", line 52' in baseline.stderr, "product guard")
        (OUT / (key + ".default.err")).write_bytes(baseline.stderr)
    print("cli", digest(cli), "entry", ENTRY, "archive", SDIST, flush=True)


def configure(pbs):
    check(digest(pbs / "lib/libpython3.12.so.1.0") == LIB, "PBS library identity")
    cfg = dict(schema=1, python_version="3.12.13", development=True, home=str(pbs),
               library=str(pbs / "lib/libpython3.12.so.1.0"), shim=str(OUT / "shim/libryupy_cpython.so"),
               search_paths=[str(pbs / "lib/python3.12"), str(pbs / "lib/python3.12/lib-dynload")],
               modules=[], container_transfer="proxy")
    (BIN / "host.json").write_text(json.dumps(cfg))
    for obj in (OUT / "baseline").glob("*.dll"):
        shutil.copy(obj, BIN)
    shutil.copy(OUT / "layout.so", BIN)
    (BIN / "RyuPy.CPython.Tests.runtimeconfig.json").write_text(json.dumps(dict(
        runtimeOptions=dict(tfm="net10.0", framework=dict(name="Microsoft.NETCore.App", version="10.0.0")))))
    return cfg


def run(cfg, key, arm, mode="utf8", runtime="baseline", error=None):
    tag = "-".join((key, arm, mode, runtime))
    runtime_path = OUT / runtime / "RyuPy.Runtime.dll"
    host = OUT / arm / "RyuPy.CPython.Tests.dll"
    shutil.copy(runtime_path, BIN)
    shutil.copy(host, BIN)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("RYUPY_", "CIL_RECEIPT"))}
    env.update(RYUPY_CPYTHON_NATIVE_METHODS="1", RYUPY_CPYTHON_EXECUTION_AUDIT="1",
               RYUPY_CPYTHON_REPORT=str(OUT / (tag + ".json")), DOTNET_TieredCompilation="1")
    if runtime == "traced":
        env["CIL_RECEIPT_PATH"] = str(OUT / (tag + ".methods"))
    phases = OUT / (tag + ".phases")
    pe = BIN / (key + ".dll")
    p = subprocess.run(["dotnet", host.name, BIN / "host.json", pe, mode, phases],
                       cwd=BIN, env=env, capture_output=True)
    (OUT / (tag + ".out")).write_bytes(p.stdout)
    (OUT / (tag + ".err")).write_bytes(p.stderr)
    if error:
        check(p.returncode == 1 and error in p.stderr and not p.stdout, (tag, p.stderr))
    else:
        check(not p.stderr and not p.returncode, (tag, p.stderr))
        check(p.stdout == (OUT / (key + ".expected")).read_bytes(), tag + " CP output")
    r = json.loads((OUT / (tag + ".json")).read_text())
    a = r["execution_audit"]
    check(all(a[k] for k in ("enabled", "hook_installed", "finalized")), tag)
    check(not any(a[k] for k in ("dropped_frames", "coverage_failures", "complete", "startup_complete")), tag)
    check(r["state"] == "closed" and all(not r[k] for k in ("active_leases", "handles", "late_releases", "managed_roots")), tag)
    check(r["python_library"] == cfg["library"] and r["shim_library"] == cfg["shim"], tag)
    rows = [line.split("\t") for line in phases.read_text().splitlines()]
    check(all(live == "0" for _, live, _ in rows), tag)
    counts = [int(n) for _, _, n in rows]
    expected = [0, 0, 1, 222, 224, 224, 224, 225] if arm == "D" else [0] * 8
    check(counts == expected and r["call_carriers"]["native_calls"] == expected[-1], (tag, counts))
    print(tag, p.returncode, digest(pe), digest(runtime_path), digest(host), sha256(p.stdout).hexdigest(),
          sha256(p.stderr).hexdigest(), r["bridge_calls"], a["startup_frames"], a["runtime_frames"], flush=True)
    return r


def observe():
    observer = OUT / "observer"
    shutil.copy(BIN / "RyuPy.CPython.Tests.runtimeconfig.json", observer)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("RYUPY_", "CIL_RECEIPT"))}
    env.update(RYUPY_CPYTHON_NATIVE_METHODS="1", RYUPY_CPYTHON_EXECUTION_AUDIT="1",
               RYUPY_CPYTHON_REPORT=str(observer / "carrier.json"))
    result = subprocess.run(["dotnet", "RyuPy.CPython.Tests.dll", BIN / "host.json"], cwd=observer,
                            env=env, capture_output=True, check=True)
    check(not result.stderr, result.stderr)
    (observer / "carrier.tsv").write_bytes(result.stdout)
    rows = [row.split("\t") for row in result.stdout.decode().splitlines()]
    check(len(rows) == 221, "unexpected registration volume")
    for index, (name, target, before, after, old, new) in enumerate(rows):
        check(name == "SynchronizeMirrorAttribute" and target.endswith(":False"), target)
        check([int(before), int(after), int(old), int(new)] == [index, index + 1, 0, 0], target)
    audit = json.loads((observer / "carrier.json").read_text())["execution_audit"]
    check(audit["runtime_frames"] == len(rows) and not audit["dropped_frames"], "carrier count")
    return sorted(tuple(sorted(x.items())) for x in audit["frames"] if x["phase"] == "startup")


def verify(cfg):
    reference = observe()
    modules = None
    for arm in ("D", "E"):
        for key in KEYS:
            runtime = "binary" if key == "wrapped" else "baseline"
            err = b"NotImplementedError: codec outside frozen utf-8 interface" if key in ("cold", "unknown") else None
            r = run(cfg, key, arm, runtime=runtime, error=err)
            audit = r["execution_audit"]
            rows = [x for x in audit["frames"] if x["phase"] == "startup"]
            start = sorted(tuple(sorted(x.items())) for x in rows)
            if modules is None:
                modules = r["module_paths"]
            check(reference == start and modules == r["module_paths"] and audit["startup_frames"] > 0, key)
            frames = [x for x in audit["frames"] if x["phase"] == "runtime"]
            check(audit["runtime_frames"] == (225 if arm == "D" else 0) + (10 if key == "wrapped" else 0), key)
            code = {(x["file"], x["qualname"], x["first_line"]): x["calls"] for x in frames if x["origin"] != "call_carrier_glue"}
            helpers = {"BufferedIncrementalDecoder.__init__": 309, "IncrementalDecoder.__init__": 260,
                       "IncrementalEncoder.__init__": 186, "BufferedIncrementalDecoder.reset": 327, "IncrementalDecoder.reset": 276}
            wanted = {("<frozen codecs>", f, first): 2 for f, first in helpers.items()} if key == "wrapped" else {}
            check(code == wanted, code)
    for key in ("click_sample", "wrapped"):
        run(cfg, key, "E", "none", error=b"runtime bases currently require an ordinary user class")
        traces = []
        for arm in ("D", "E"):
            run(cfg, key, arm, runtime="traced")
            traces.append((OUT / f"{key}-{arm}-utf8-traced.methods").read_bytes())
        check(traces[0] == traces[1], "changed method trace")
        seen = Counter()
        for line in traces[0].decode().splitlines():
            file, fn, assembly, _, token, method, offset, body = line.split("\t")
            if assembly == key and offset == "0" and method.endswith("_" + fn):
                check(len(body) == 64, method)
                seen[(file, fn, token)] += 1
        targets = {"click_sample.py": {"greet": [1]}, "core.py": {"main": [1], "invoke": [1, 1]},
                   "utils.py": {"echo": [2]}} if key == "click_sample" else {
                   "_compat.py": {"__init__": [2, 2], "__del__": [2], "readable": [2],
                                  "seekable": [2], "writable": [2], "__getattr__": [10]}}
        cp = []
        for row in (OUT / (key + ".cp.methods")).read_text().splitlines():
            file, fn, line, n = row.split()
            cp.append((file, fn.split(".")[-1], int(n)))
        for file, names in targets.items():
            for fn, counts in names.items():
                check(sorted(c for f, n, c in cp if (f, n) == (file, fn)) == counts, ("CP", file, fn))
                check(sorted(v for (f, n, _), v in seen.items() if (f, n) == (file, fn)) == counts, (file, fn))
    run(cfg, "click_sample", "E", "root", error=b"module 'codecs' has no attribute 'lookup'")
    run(cfg, "wrapped", "E", error=b"a bytes-like object is required, not 'bytes'")
    for key in ("cold", "unknown"):
        r = run(cfg, key, "E", "raw-control")
        check(r["execution_audit"]["runtime_frames"] > 0, key)
        check(("encodings.cp1252" in r["module_paths"]) == (key == "cold"), key)


if __name__ == "__main__":
    cli, pbs, archive = map(Path, sys.argv[1:])
    prepare(cli, pbs, archive)
    verify(configure(pbs))
