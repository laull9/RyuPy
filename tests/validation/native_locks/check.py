"""同一次 CP 对照、CLI 自带运行时和独立搬迁；不把原生锁等同完整线程库。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

assert __debug__ and sys.version_info[:3] == (3, 12, 13)
arm, cli, cp39 = sys.argv[1:]
assert arm in ("base", "trial")
here = Path(__file__).resolve().parent
target = Path(cli).parent
runtime, = target.glob("build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
digest = lambda p: sha256(p.read_bytes()).hexdigest()
print("inputs", arm, digest(Path(cli)), digest(runtime), flush=True)
env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_", "LD_"))}
clean = dict(env, PATH="", PYTHONPATH="/missing", PYTHONHOME="/missing")
print("phase=directory-JIT --native; relocated source removed; no AOT or package claim", flush=True)


def checked(args, cwd, env=env):
    got = subprocess.run(args, cwd=cwd, env=env, timeout=120, capture_output=True)
    print(Path(args[0]).name, got.returncode, got.stdout, got.stderr[:2000], flush=True)
    return got


for name in ("cache_locks", "argument_order"):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        src = root / "entry.py"
        src.write_bytes((here / (name + ".py")).read_bytes())
        print(name, digest(src), flush=True)
        ref = checked([sys.executable, "-IBS", src], root)
        assert not ref.returncode and not ref.stderr and ref.stdout
        if name == "cache_locks":
            old = checked([cp39, "-IBS", src], root)
            assert not old.returncode and not old.stderr and old.stdout == ref.stdout
        out = root / "out"
        built = checked([cli, "--native", "build", src, "-o", out, "--diagnostic-stages"], root)
        assert not built.returncode
        src.unlink()
        moved = out.rename(root / "搬迁 缓存")
        dll, = moved.rglob("RyuPy.Runtime.dll")
        pe = dll.parent / "entry.dll"
        assert digest(dll) == digest(runtime)
        assert not any("python" in f.name.lower() or f.suffix in (".py", ".pyc") for f in moved.rglob("*"))
        owners = json.loads((dll.parent / "module-environment.json").read_bytes())["modules"]
        assert len(owners) == 1 and owners[0]["module"] == "__main__" and owners[0]["compiled"] is True
        assert all(not m.get("provider_namespace") for m in owners)
        print("artifact", digest(pe), digest(dll), owners, flush=True)
        plan = json.loads((dll.parent / "entry.source-plan.json").read_bytes())["modules"]
        assert {k: v.get("provider") for k, v in plan.items()} == {
            "__main__": "user_source", "_thread": "csharp_runtime"}
        print("providers", {k: v.get("provider") for k, v in plan.items()}, flush=True)
        got = checked([moved / "entry"], root, dict(clean, LD_DEBUG="libs", LD_DEBUG_OUTPUT=str(root / "loaded")))
        traces = list(root.glob("loaded.*"))
        assert traces
        log = b"".join(p.read_bytes() for p in traces).lower()
        assert b"libcoreclr.so" in log and b"libpython" not in log
        print("loader", len(traces), "coreclr=yes libpython=no", flush=True)
        if arm == "base":
            assert got.returncode == 1 and not got.stdout and b"allocate_lock" in got.stderr
            expected = (b"AttributeError: module '_thread' has no attribute 'allocate_lock'" if name == "cache_locks"
                        else b"ImportError: cannot import name 'allocate_lock' from '_thread'")
            assert expected in got.stderr
        else:
            assert not got.returncode and not got.stderr and got.stdout == ref.stdout
