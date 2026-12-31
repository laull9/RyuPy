"""Fresh ordinary wall-clock sampling; no stats injection or custom timer."""
import hashlib
import json
import math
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
assert work.name == "geo-paired-work" and not work.is_relative_to(repo)
cp_source = work / "cp-source/geographiclib-2.2"
fixture = Path(__file__).with_name("bulk_gis.py")

def digest(data):
    return hashlib.sha256(data).hexdigest()

stems = ("bulk_gis", "summary_gis")
versions = ("previous", "candidate")
arms = ("CPython", "previous-JIT", "candidate-JIT", "previous-OneFile", "candidate-OneFile")
commands = {}
entrances = {}
for stem in stems:
    cp = cp_source / (stem + ".py")
    caller = fixture.with_name(stem + ".py")
    assert cp.read_bytes() == caller.read_bytes()
    commands[stem] = {"CPython": [str(python), "-BS", str(cp)]}
    for version in versions:
        source = work / (version + "-source/geographiclib-2.2") / (stem + ".py")
        assert cp.read_bytes() == source.read_bytes()
        label = version + "-" + stem
        jit_out = work / (label + "-jit-out")
        aot_out = work / (label + "-aot-out")
        jit_dll = verified_managed(jit_out, stem)
        outer = verified_native(aot_out, SimpleNamespace(name=stem),
                                (work / (label + "-aot-build.err")).read_bytes(), mode="onefile")
        assert jit_dll.read_bytes()[:2] == b"MZ"
        assert outer.read_bytes()[:6] == b"\x7fELF\x02\x01"
        assert list(outer.parent.iterdir()) == [outer]
        dist = aot_out / (stem + ".dist")
        assert dist.is_dir()
        for root in (dist, jit_out):
            inventory = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
            assert not any(p.suffix.lower() in (".py", ".pyc", ".pyo") or
                           "libpython" in p.name.lower() or
                           p.name.lower() in ("cpython-provider.json", "ryupy-cpython.json")
                           for p in root.rglob("*"))
            print("ordinary inventory", label, str(root), json.dumps(inventory), flush=True)
        moved = work / (label + " moved OneFile")
        moved.mkdir()
        binary = moved / stem
        shutil.copy2(outer, binary)
        binary_sha = digest(binary.read_bytes())
        assert binary_sha == digest(outer.read_bytes())
        jit_sha = digest(jit_dll.read_bytes())
        entrances[(stem,version)] = (jit_dll, jit_sha, binary, binary_sha)
        print("ordinary entrances", json.dumps({
            "stem": stem, "version": version, "caller_sha256": digest(caller.read_bytes()),
            "jit_dll": str(jit_dll), "jit_sha256": jit_sha,
            "moved_onefile": str(binary), "onefile_sha256": binary_sha,
            "onefile_size": binary.stat().st_size,
            "jit_build_seconds": (work / (label + "-jit-build.time")).read_text(),
            "onefile_build_seconds": (work / (label + "-aot-build.time")).read_text(),
        }), flush=True)
        commands[stem][version + "-JIT"] = [str(dotnet), str(jit_dll)]
        commands[stem][version + "-OneFile"] = [str(binary)]

for version in versions:
    shutil.rmtree(work / (version + "-source"))
    for stem in stems:
        shutil.rmtree(work / (version + "-" + stem + "-aot-out"))
(work / "geographiclib.tar.gz").unlink()
assert not (work / "geographiclib.tar.gz").exists()
assert all(not (work / (version + "-source")).exists() for version in versions)
assert all(not (work / (version + "-" + stem + "-aot-out")).exists()
           for version in versions for stem in stems)

oracles = {}
index = 0
sizes = (32, 64)
samples = {n: {arm: [] for arm in arms} for n in sizes}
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

def validate_summary(data, n):
    rows = data.decode("ascii").splitlines()
    assert len(rows) == 4 and data.endswith(b"\n")
    routes = n * (n - 1)
    dr, wp, tiles, finished = (row.split(" ") for row in rows)
    assert len(dr) == 5 and dr[:2] == ["routes", str(routes)]
    assert len(wp) == 6 and wp[:2] == ["waypoints", str(3 * routes)]
    assert len(tiles) == 4 and tiles[:2] == ["tiles", str(n)]
    assert finished == ["finished", "geographiclib-summary", str(n),
                        str(routes), str(n), str(routes*5 + n*6)]
    distance, shortest, longest = map(float, dr[2:])
    min_lat, max_lat, min_lon, max_lon = map(float, wp[2:])
    perimeter, area = map(float, tiles[2:])
    assert all(math.isfinite(x) for x in (distance, shortest, longest,
               min_lat, max_lat, min_lon, max_lon, perimeter, area))
    assert 0 <= shortest <= longest <= distance and -90 <= min_lat <= max_lat <= 90
    assert min_lon <= max_lon and perimeter > 0

def sample(stem, n, arm, phase, round_number):
    global index
    scratch = work / ("sample-" + str(index))
    index += 1
    scratch.mkdir()
    cwd, home, tmp = (scratch / k for k in ("cwd", "home", "tmp"))
    for path in (cwd, home, tmp):
        path.mkdir()
    env = dict(PATH="", HOME=str(home), TMPDIR=str(tmp),
               XDG_CACHE_HOME=str(home / ".cache"), LANG="C.UTF-8", LC_ALL="C.UTF-8",
               NO_COLOR="1", PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1",
               DOTNET_ROOT=str(dotnet.parent) if arm.endswith("-JIT") else "/absent",
               DOTNET_NOLOGO="1", DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
               DOTNET_CLI_TELEMETRY_OPTOUT="1")
    command = commands[stem][arm] + ([str(n)] if stem == "summary_gis" else [])
    value = run_once(command, env, cwd, stats_env=None)
    oracle = oracles.get((stem, n))
    valid = value.exit_code == 0 and value.stderr == b"" and not value.stats
    if oracle is not None:
        valid = valid and value.stdout == oracle
    row = dict(stem=stem, size=n, phase=phase, round=round_number, arm=arm,
               sample_index=index-1, wall_ms=value.wall_ms, exit=value.exit_code,
               stdout_bytes=len(value.stdout), stdout_sha256=digest(value.stdout),
               stderr_bytes=len(value.stderr), stderr_sha256=digest(value.stderr),
               raw_exact=valid if oracle is not None else None)
    print("sample", json.dumps(row, sort_keys=True), flush=True)
    if not valid:
        print("stderr", repr(value.stderr), flush=True)
        if oracle is not None:
            reference, actual = oracle.splitlines(), value.stdout.splitlines()
            for k, (left, right) in enumerate(zip(reference, actual)):
                if left != right:
                    print("raw mismatch line", k, repr(left), repr(right), flush=True)
                    break
            print("raw line counts", len(reference), len(actual), flush=True)
        raise RuntimeError("HOLD: raw output/exit or ordinary uninstrumented execution mismatch")
    if oracle is None:
        assert arm == "CPython" and phase == "preflight"
        if stem == "bulk_gis":
            assert n == 64
            validate_output(value.stdout)
        else:
            validate_summary(value.stdout, n)
        oracles[(stem,n)] = value.stdout
        if stem == "summary_gis":
            print("raw summary reference", n, repr(value.stdout), flush=True)
    if arm.endswith("-OneFile"):
        binary = entrances[(stem,arm.removesuffix("-OneFile"))][2]
        assert list(binary.parent.iterdir()) == [binary] and not list(tmp.iterdir())
    if phase == "preflight" and value.wall_ms > 30000:
        raise RuntimeError("HOLD: preflight exceeded the predeclared 30 second cap")
    if phase == "measured":
        samples[n][arm].append(value.wall_ms)

# Retain unchanged full-output caller only as an exact correctness preflight.
for arm in arms:
    sample("bulk_gis", 64, arm, "preflight", 0)
for n in sizes:
    for arm in arms:
        sample("summary_gis", n, arm, "preflight", 0)
# Odd-arm Williams sequence, its label rotations and reversals.
williams = (0, 1, 4, 2, 3)
for phase, rounds in (("warmup", 10), ("measured", 30)):
    for r in range(rounds):
        size_order = sizes if r % 2 == 0 else sizes[::-1]
        for n in size_order:
            offset = (r + (n == 64)) % len(arms)
            order = tuple(arms[(v + offset) % len(arms)] for v in williams)
            if r % 10 >= 5:
                order = order[::-1]
            orders.append(dict(phase=phase, round=r, size=n, order=order))
            for arm in order:
                sample("summary_gis", n, arm, phase, r)

assert index == 415 and {len(v) for group in samples.values() for v in group.values()} == {30}
assert len(orders) == 80
for phase, rounds in (("warmup", 10), ("measured", 30)):
    subset = [r for r in orders if r["phase"] == phase]
    assert len(subset) == 2*rounds
    for n in sizes:
        picks = [r for r in subset if r["size"] == n]
        assert len(picks) == rounds
        assert all(sum(row["order"][p] == a for row in picks) == rounds//5
                   for p in range(5) for a in arms)
for (stem,version), (jit, jit_sha, binary, binary_sha) in entrances.items():
    assert digest(jit.read_bytes()) == jit_sha and digest(binary.read_bytes()) == binary_sha
    assert list(binary.parent.iterdir()) == [binary]
    assert not (work / (version + "-" + stem + "-aot-out")).exists()
    assert not (work / (version + "-source")).exists()
    assert (cp_source / (stem + ".py")).read_bytes() == fixture.with_name(stem + ".py").read_bytes()
summary = {}
for n in sizes:
    group = {}
    for arm, values in samples[n].items():
        median = statistics.median(values)
        group[arm] = dict(count=len(values), median_ms=median, min_ms=min(values),
                          max_ms=max(values), spread=(max(values)-min(values))/median,
                          public_calls_per_second=(n*(n-1)*5+n*6)/(median/1000),
                          measured_ms=values)
    comparison = {}
    cp = samples[n]["CPython"]
    for mode in ("JIT","OneFile"):
        old_name, new_name = "previous-"+mode, "candidate-"+mode
        old, new = samples[n][old_name], samples[n][new_name]
        comparison[mode] = dict(
            previous_over_candidate=group[old_name]["median_ms"]/group[new_name]["median_ms"],
            cp_over_previous=group["CPython"]["median_ms"]/group[old_name]["median_ms"],
            cp_over_candidate=group["CPython"]["median_ms"]/group[new_name]["median_ms"],
            paired_old_over_new_median=statistics.median(a/b for a,b in zip(old,new)),
            paired_new_minus_old_ms_median=statistics.median(b-a for a,b in zip(old,new)),
            paired_previous_excess_cp_ms_median=statistics.median(a-c for a,c in zip(old,cp)),
            paired_candidate_excess_cp_ms_median=statistics.median(b-c for b,c in zip(new,cp)))
    oracle = oracles[("summary_gis", n)]
    summary[n] = dict(arms=group, comparison=comparison, stdout_bytes=len(oracle),
                      stdout_sha256=digest(oracle), public_calls=n*(n-1)*5+n*6)
full = oracles[("bulk_gis",64)]
print("sampling_order", json.dumps(orders), flush=True)
print("paired_bulk_summary_results", json.dumps({
    "all_415_raw_correct": True, "full_output_preflight_only": True,
    "full_stdout_bytes": len(full), "full_stdout_sha256": digest(full),
    "startup_import_aggregation_output_included": True, "build_excluded": True,
    "pic": "ordinary default enabled", "sizes": summary,
}, sort_keys=True), flush=True)
