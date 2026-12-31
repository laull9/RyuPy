"""Strict baseline: distinguish known boolean leaf defect from unrelated controls."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(repo / "tests"))
from benchlib.artifact import verified_native

cli, cp39, cp312 = map(Path, sys.argv[1:])
fixture = Path(__file__).with_name("entry.py")
def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

t = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
work = t / "bool-bitwise-work"
work.mkdir()
project = work / "source-build"
project.mkdir()
src = project / "entry.py"
shutil.copy2(fixture, src)
assert digest(src) == digest(fixture)
print("frozen fixture", digest(fixture), flush=True)

def run(label, cmd, cwd, env, timeout=300):
    actual = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=timeout)
    print("BEGIN", label, "exit", actual.returncode,
          "stdout_sha256", hashlib.sha256(actual.stdout).hexdigest(),
          "stderr_sha256", hashlib.sha256(actual.stderr).hexdigest(), flush=True)
    print(actual.stdout.decode("utf-8"), end="", flush=True)
    print("stderr", repr(actual.stderr), flush=True)
    (work / (label + ".out")).write_bytes(actual.stdout)
    (work / (label + ".err")).write_bytes(actual.stderr)
    assert actual.returncode == 0 and actual.stderr == b"", label
    return actual.stdout

env = {k:v for k,v in os.environ.items() if not k.startswith(("PYTHONPATH", "PYTHONHOME", "RYUPY_PIC"))}
cp = run("cp39", [cp39, "-BS", fixture], work, env)
assert run("cp312", [cp312, "-BS", fixture], work, env) == cp
rows = cp.decode("ascii").splitlines()
assert len(rows) == 255 and rows[-1] == "finished boolean-bitwise"
assert len([r for r in rows if r.startswith("T ")]) == 48
assert len([r for r in rows if r.startswith("I ")]) == 176
assert len([r for r in rows if r.startswith(("C ", "R "))]) == 24
assert len([r for r in rows if r.startswith("U ")]) == 6
expected_old = []
truth_keys = set()
for row in rows:
    fields = row.split(" ")
    if fields[0] == "T":
        _, mode, op, a, b, kind, value, istrue, isfalse = fields
        assert mode in ("literal", "annotated", "ordinary", "augmented")
        assert a in ("True", "False") and b in ("True", "False")
        left, right = a == "True", b == "True"
        result = {"and": left & right, "or": left | right, "xor": left ^ right}[op]
        assert (kind, value, istrue, isfalse) == ("bool", repr(result), repr(result), repr(not result))
        truth_keys.add((mode,op,a,b))
        expected_old.append(" ".join(fields[:5] + ["int", str(int(result)), "False", "False"]))
    elif fields[0] == "U":
        assert fields[2] == "True"
        expected_old.append(" ".join(fields[:2] + ["False"]))
    else:
        expected_old.append(row)
assert len(truth_keys) == 48
old_bytes = ("\n".join(expected_old) + "\n").encode("ascii")

def verify_baseline(label, actual):
    if actual != old_bytes:
        actual_rows = actual.decode("utf-8").splitlines()
        for index, (want, got) in enumerate(zip(expected_old, actual_rows)):
            if want != got:
                print("unexpected actual row", index, repr(want), repr(got), flush=True)
                break
        print("row lengths", len(expected_old), len(actual_rows), flush=True)
        raise RuntimeError("HOLD: baseline differs outside precisely predeclared defect/unsupported rows")
    print("BASELINE_EXACT", label, "truth_type_identity_defects", 48,
          "mixed_arith_shift_exact", 176, "callback_exact", 24,
          "unsupported_operator_exports", 6, flush=True)

for pic in ("0","1"):
    label = "jit-pic" + pic
    verify_baseline(label, run(label, [cli, "--native", "run", src], project,
                               dict(env, RYUPY_PIC=pic)))

out = project / "build"
build = subprocess.run([cli, "--native", "build", src, "--onefile", "-o", out],
                       cwd=project, env=env, capture_output=True, timeout=1200)
print("BUILD", build.returncode, build.stdout.decode("utf-8"), build.stderr.decode("utf-8"),
      flush=True)
assert build.returncode == 0
outer = verified_native(out, SimpleNamespace(name="entry"), build.stderr, mode="onefile")
assert outer.read_bytes()[:6] == b"\x7fELF\x02\x01" and list(outer.parent.iterdir()) == [outer]
dist = out / "entry.dist"
assert dist.is_dir()
assert not any(p.suffix.lower() in (".py", ".pyc", ".pyo") or
               "libpython" in p.name.lower() or
               p.name.lower() in ("cpython-provider.json", "ryupy-cpython.json")
               for p in dist.rglob("*"))
moved = work / "boolean moved"
moved.mkdir()
binary = moved / "entry"
shutil.copy2(outer,binary)
sha = digest(binary)
assert sha == digest(outer) and digest(src) == digest(fixture)
shutil.rmtree(project)
assert not src.exists() and not out.exists()
scratch = work / "clean"
scratch.mkdir()
cwd, home, tmp = (scratch / name for name in ("cwd","home","tmp"))
for p in (cwd,home,tmp):
    p.mkdir()
clean = dict(PATH="",HOME=str(home),TMPDIR=str(tmp),XDG_CACHE_HOME=str(home/".cache"),
             DOTNET_ROOT="/absent",LANG="C.UTF-8",LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
verify_baseline("onefile-moved", run("onefile-moved", [binary],cwd,clean))
assert list(moved.iterdir()) == [binary] and sha == digest(binary) and not list(tmp.iterdir())
print("BASELINE_COMPLETE", sha, "source_deleted", not project.exists(), flush=True)
