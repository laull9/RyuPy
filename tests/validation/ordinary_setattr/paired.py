"""Linux official JIT A/B: old silent failure, repaired outputs and no-hook records.

The direct runtime DLL is verified in each directory. Timing is diagnostic
only: separate fresh processes, unpinned hosts, no performance threshold.
"""
from hashlib import sha256
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
SILENT = "adffec02eb468f96b37283f30a167e54829a510b77c4f37a9e66dfb2dc9120a2"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build(entry, cli, runtime, folder):
    subprocess.run([cli, "--native", "build", entry, "-o", folder], check=True, timeout=180)
    dll = folder / "internal/RyuPy.Runtime.dll"
    if digest(dll) != digest(runtime):
        raise RuntimeError(("unexpected runtime", cli, dll))
    print(entry.name, cli.name, digest(dll), digest(folder / "internal" / (entry.stem + ".dll")))
    return folder / entry.stem


def cpu():
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return ru.ru_utime + ru.ru_stime


def run(app, pic, expected):
    env = os.environ.copy()
    if not pic:
        env["RYUPY_PIC"] = "0"
    start, before = time.monotonic(), cpu()
    p = subprocess.run([app], cwd=app.parent, env=env, capture_output=True, timeout=180)
    wall, work = time.monotonic() - start, cpu() - before
    if p.returncode or p.stderr or sha256(p.stdout).hexdigest() != expected:
        raise RuntimeError((app, p.returncode, p.stdout, p.stderr, expected))
    print(app.parent.name, "default" if pic else "off", expected, wall, work, flush=True)


def main(a, a_runtime, b, b_runtime):
    if "RYUPY_RUNTIME_DIR" in os.environ or "RYUPY_PIC" in os.environ or digest(a_runtime) == digest(b_runtime):
        raise RuntimeError("uncontrolled environment or identical runtime")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for entry in (HERE / "setter.py", HERE.parents[1] / "benchmarks/records.py"):
            p = subprocess.run([sys.executable, "-IBS", entry], capture_output=True, check=True, timeout=90)
            if p.stderr or not p.stdout or sha256(p.stdout).hexdigest() == SILENT:
                raise RuntimeError("unexpected CP output")
            expected = sha256(p.stdout).hexdigest()
            apps = dict(A=build(entry, a, a_runtime, root / ("A-" + entry.stem)),
                        B=build(entry, b, b_runtime, root / ("B-" + entry.stem)))
            for pic in (True, False):
                if entry.name == "setter.py":
                    run(apps["A"], pic, SILENT)
                    run(apps["B"], pic, expected)
                else:
                    for arm in "ABBABAAB":
                        run(apps[arm], pic, expected)


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
