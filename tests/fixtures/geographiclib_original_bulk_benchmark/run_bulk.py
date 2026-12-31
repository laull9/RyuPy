"""Fresh ordinary wall-clock sampling; no stats injection or custom timer."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import sys
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(repo / "tests"))
from benchlib.artifact import verified_managed, verified_native
from benchlib.measure import run_once

work = Path(sys.argv[1]).resolve(strict=True)
python = Path(sys.argv[2]).absolute()
dotnet = Path(sys.argv[3]).resolve(strict=True)
assert python.is_file() and os.access(python, os.X_OK)
assert work.parent == Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
assert work.name == "geo-bulk-work" and not work.is_relative_to(repo)
cp_source = work / "cp-source/geographiclib-2.2"
native_source = work / "native-source/geographiclib-2.2"
cp_entry = cp_source / "bulk_gis.py"
native_entry = native_source / "bulk_gis.py"
fixture = Path(__file__).with_name("bulk_gis.py")
assert cp_entry.read_bytes() == native_entry.read_bytes() == fixture.read_bytes()

def digest(data):
    return hashlib.sha256(data).hexdigest()

jit_out = work / "jit-out"
aot_out = work / "aot-out"
jit_dll = verified_managed(jit_out, "bulk_gis")
outer = verified_native(aot_out, SimpleNamespace(name="bulk_gis"),
                        (work / "aot-build.err").read_bytes(), mode="onefile")
assert jit_dll.is_file() and jit_dll.read_bytes()[:2] == b"MZ"
assert outer.read_bytes()[:6] == b"\x7fELF\x02\x01"
assert list(outer.parent.iterdir()) == [outer]
dist = aot_out / "bulk_gis.dist"
assert dist.is_dir()
assert not any(p.suffix.lower() in (".py", ".pyc", ".pyo") or
               "libpython" in p.name.lower() or
               p.name.lower() in ("cpython-provider.json", "ryupy-cpython.json")
               for p in dist.rglob("*"))
moved = work / "moved OneFile"
moved.mkdir()
binary = moved / "bulk_gis"
shutil.copy2(outer, binary)
binary_sha = digest(binary.read_bytes())
assert binary_sha == digest(outer.read_bytes())
print("ordinary entrances", json.dumps({
    "caller_sha256": digest(fixture.read_bytes()),
    "jit_dll": str(jit_dll), "jit_sha256": digest(jit_dll.read_bytes()),
    "moved_onefile": str(binary), "onefile_sha256": binary_sha,
    "onefile_size": binary.stat().st_size,
    "jit_build_seconds": (work / "jit-build.time").read_text(),
    "onefile_build_seconds": (work / "aot-build.time").read_text(),
}, ensure_ascii=False), flush=True)

# Only this run's own source/build roots. CPython keeps its separate,
# unchanged source input. No historical artifact is read or materialized.
shutil.rmtree(work / "native-source")
shutil.rmtree(aot_out)
(work / "geographiclib.tar.gz").unlink()
assert not native_source.exists() and not aot_out.exists()
assert not (work / "geographiclib.tar.gz").exists() and cp_entry.is_file()
assert jit_dll.is_file() and list(moved.iterdir()) == [binary]

commands = {
    "CPython": [str(python), "-BS", str(cp_entry)],
    "JIT": [str(dotnet), str(jit_dll)],
    "OneFile": [str(binary)],
}
arms = tuple(commands)
oracle = None
index = 0
samples = {arm: [] for arm in arms}
orders = []

def validate_output(data):
    rows = data.splitlines()
    assert len(rows) == 4097 and data.endswith(b"\n"), len(rows)
    route = 0
    for i in range(64):
        for j in range(64):
            if i != j:
                assert rows[route].startswith(f"R {i} {j} ".encode("ascii")), (i, j)
                route += 1
    assert route == 4032
    for i in range(64):
        assert rows[route + i].startswith(f"T {i} 4 ".encode("ascii")), i
    assert rows[-1] == b"finished geographiclib-bulk 4032 64 20544"

def sample(arm, phase, n):
    global oracle, index
    scratch = work / ("sample-" + str(index))
    index += 1
    scratch.mkdir()
    cwd, home, tmp = (scratch / k for k in ("cwd", "home", "tmp"))
    for path in (cwd, home, tmp):
        path.mkdir()
    env = dict(PATH="", HOME=str(home), TMPDIR=str(tmp),
               XDG_CACHE_HOME=str(home / ".cache"), LANG="C.UTF-8", LC_ALL="C.UTF-8",
               NO_COLOR="1", PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1",
               DOTNET_ROOT=str(dotnet.parent) if arm == "JIT" else "/absent",
               DOTNET_NOLOGO="1", DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
               DOTNET_CLI_TELEMETRY_OPTOUT="1")
    value = run_once(commands[arm], env, cwd, stats_env=None)
    valid = value.exit_code == 0 and value.stderr == b"" and not value.stats
    if oracle is not None:
        valid = valid and value.stdout == oracle
    row = dict(phase=phase, round=n, arm=arm, wall_ms=value.wall_ms,
               exit=value.exit_code, stdout_bytes=len(value.stdout),
               stdout_sha256=digest(value.stdout), stderr_bytes=len(value.stderr),
               stderr_sha256=digest(value.stderr), raw_exact=valid if oracle is not None else None)
    print("sample", json.dumps(row, sort_keys=True), flush=True)
    if not valid:
        print("stderr", repr(value.stderr), flush=True)
        if oracle is not None:
            # Preserve first differing complete line in the official log.
            reference, actual = oracle.splitlines(), value.stdout.splitlines()
            for k, (left, right) in enumerate(zip(reference, actual)):
                if left != right:
                    print("raw mismatch line", k, repr(left), repr(right), flush=True)
                    break
            print("raw line counts", len(reference), len(actual), flush=True)
        (scratch / "actual.out").write_bytes(value.stdout)
        (scratch / "actual.err").write_bytes(value.stderr)
        raise RuntimeError("HOLD: raw output/exit or ordinary uninstrumented execution mismatch")
    if oracle is None:
        assert arm == "CPython" and phase == "preflight"
        validate_output(value.stdout)
        oracle = value.stdout
        (work / "cpython-preflight.out").write_bytes(oracle)
    if arm == "OneFile":
        assert list(moved.iterdir()) == [binary] and not list(tmp.iterdir())
    if phase == "preflight" and value.wall_ms > 30000:
        raise RuntimeError("HOLD: preflight exceeded the predeclared 30 second cap")
    if phase == "measured":
        samples[arm].append(value.wall_ms)

for arm in arms:
    sample(arm, "preflight", 0)
for phase, rounds in (("warmup", 6), ("measured", 24)):
    for n in range(rounds):
        order = arms[n % len(arms):] + arms[:n % len(arms)]
        orders.append(dict(phase=phase, round=n, order=order))
        for arm in order:
            sample(arm, phase, n)

assert index == 93 and {len(v) for v in samples.values()} == {24}
assert digest(binary.read_bytes()) == binary_sha and list(moved.iterdir()) == [binary]
assert not native_source.exists() and not aot_out.exists()
assert cp_entry.read_bytes() == fixture.read_bytes()
summary = {}
for arm, values in samples.items():
    median = statistics.median(values)
    summary[arm] = dict(count=len(values), median_ms=median, min_ms=min(values),
                        max_ms=max(values), spread=(max(values)-min(values))/median,
                        public_calls_per_second=20544 / (median/1000),
                        measured_ms=values)
print("sampling_order", json.dumps(orders), flush=True)
print("bulk_gis_summary", json.dumps({
    "workload": "4032 ordered routes with three waypoints, 64 four-vertex tiles",
    "public_calls": 20544, "stdout_rows": 4097, "stdout_bytes": len(oracle),
    "stdout_sha256": digest(oracle), "all_93_raw_correct": True,
    "startup_import_output_included": True, "build_excluded": True,
    "cpython_batch_at_least_300ms": summary["CPython"]["median_ms"] >= 300,
    "arms": summary,
}, sort_keys=True), flush=True)
