import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

reference, arm, target, result = sys.argv[1:]
assert arm in {"control", "trial"} and not os.environ.get("RYUPY_RUNTIME_DIR")
d = Path(result).resolve()
d.mkdir()
src = d / "minimal.py"
fixture = runpy.run_path(reference)
src.write_bytes(fixture["cases"]["minimal"].encode())
oracle = fixture["expected"]["minimal"]
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

tool = Path(target).resolve() / "debug" / "ryupy"
dll, = tool.parent.glob("build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
print(arm, "compiler", sha(tool), "embedded", sha(dll), "source", sha(src), flush=True)
build = d / "bundle"
r = subprocess.run([tool, "--native", "build", src, "-o", build], capture_output=True, timeout=240)
(d / "build.stdout").write_bytes(r.stdout)
(d / "build.stderr").write_bytes(r.stderr)
if r.returncode and arm == "control":
    assert b"E0100" in r.stderr and b"asynccontextmanager" in r.stderr, r.stderr[-2000:]
    print("control_compile_refusal", r.returncode, flush=True)
    sys.exit(0)
assert r.returncode == 0, (arm, r.returncode, r.stderr[-2000:])
plan, = build.rglob("minimal.source-plan.json")
assert json.loads(plan.read_bytes())["modules"]["__main__"]["provider"] == "user_source"
assert json.loads(plan.read_bytes())["modules"]["contextlib"]["provider"] == "csharp_runtime"
shutil.copyfile(plan, d / "source-plan.json")
published, = build.rglob("RyuPy.Runtime.dll")
assert sha(published) == sha(dll)
assert not any("libpython" in p.name.lower() or p.name == "RyuPy.CPython.dll" or
               p.suffix.lower() in {".py", ".pyc", ".pyo", ".pyz"}
               for p in build.rglob("*"))
app, = build.rglob("minimal.dll")
assert app.read_bytes()[:2] == b"MZ"
rel = app.relative_to(build)
src.unlink()
moved = build.rename(d / "原样 搬迁")
dotnet = Path(shutil.which("dotnet")).resolve(strict=True)
trace = d / "strace.txt"
env = dict(PATH="/missing", HOME=str(d), DOTNET_ROOT=str(dotnet.parent),
           LC_ALL="C.UTF-8", PYTHONHOME="/missing", PYTHONPATH="/missing")
result = subprocess.run([shutil.which("strace"), "-f", "-s", "4096",
                         "-e", "trace=%file,execve,execveat", "-o", str(trace),
                         "--", str(dotnet), str(moved / rel)],
                        cwd=d, env=env, capture_output=True, timeout=45)
(d / "run.stdout").write_bytes(result.stdout)
(d / "run.stderr").write_bytes(result.stderr)
strace = trace.read_bytes().lower()
assert b"libpython" not in strace and b"ryupy.cpython.dll" not in strace
assert strace.count(b"execve(") == 1 and b"execveat(" not in strace
assert b"minimal.py" + b'"' not in strace  # an actual file lookup, not a metadata path in a PE
print(arm, "exit", result.returncode, "out", hashlib.sha256(result.stdout).hexdigest(),
      "PE", sha(moved / rel), flush=True)
if arm == "control":
    assert result.returncode != 0 and b"Error" in result.stderr and b"asynccontextmanager" in result.stderr
else:
    assert (result.returncode, result.stderr, hashlib.sha256(result.stdout).hexdigest()) == (0, b"", oracle)
