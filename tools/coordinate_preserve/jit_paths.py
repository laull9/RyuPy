"""只读分类原始 Markdown 两次 JIT 发射的差异，独立重放同 PE；不修补 PE 或改准入。"""
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

if not __debug__:
    raise SystemExit("需要启用断言")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("tests", "tests/aot", "tools/batch_sites")]
from fetch_projects import LOCK, STORE, download, extract
from project_gate_contract import audit_sources, load_inputs, validate_result
from run_projects_gate import write_json
from instance_class.contract import parse, pe_timestamp_equivalence, sha
from native_evidence import snapshot
from measure import CATALOG, VERSION, catalog_files

STEM = "markdown_sample"
DLL = "RyuPy.Runtime.dll"
READER = ROOT / "tests/validation/source_provenance/ci/pe_metadata.py"
RUNNER = ROOT / "target/debug/projects"


def digest(data):
    return sha256(data).hexdigest()


def decode(pe):
    assert sha(READER) == "a43bf4bb9e89ceb169b89a67c8817e8cf2312429cb251a0f36f1b9da8f469bc3"
    old, sys.argv = sys.argv, [str(READER), str(pe)]
    try:
        return runpy.run_path(str(READER))
    finally:
        sys.argv = old


def positions(meta, prefix, pid):
    # 只认 #US 内的完整 ECMA-335 字符串，精确匹配生产者 PID、目录、版本、成员。
    head = (str(prefix) + "/.ryupy-cpython-jit-").encode("utf-16-le")
    digits = str(pid).encode("utf-16-le")
    tail = "-0/compiler-sources/" + VERSION + "/"
    want = {head + digits + (tail + rel).encode("utf-16-le"): name for name, rel in CATALOG.items()}
    data = meta["b"]
    start, size = meta["streams"]["#US"]
    stop = start + size
    assert 0 < start < stop <= len(data) and data[start] == 0
    cursor, found = start + 1, {}
    while cursor < stop:
        n, width = meta["compressed"](cursor)
        cursor += width
        assert cursor + n <= stop
        if n:
            assert n & 1 and data[cursor + n - 1] in (0, 1)
            name = want.get(data[cursor:cursor + n - 1])
            if name is not None:
                assert name not in found
                found[name] = (cursor + len(head), len(digits))
        cursor += n
    assert found.keys() == CATALOG.keys()
    return found


def classify(left, right):
    # 不把分类当成 PE 等价：严格断言保留，异长或不能完全解释的差异一律不作结论。
    (a, coff, hits), (b, coff2, other) = left, right
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    receipt = dict(strict=False, lengths=[len(a), len(b)], raw=[digest(a), digest(b)],
                   differences=len(diff), first_offsets=diff[:32], classified=False)
    try:
        pe_timestamp_equivalence(a, b)
    except ValueError:
        pass
    else:
        receipt["strict"] = True
        return receipt
    if len(a) != len(b) or coff != coff2 or hits != other:
        return receipt
    roles = {i: "COFF" for i in range(coff, coff + 4)}
    for name, (offset, size) in hits.items():
        for i in range(offset, offset + size):
            assert i not in roles
            roles[i] = name
    counts = Counter(roles.get(i, "unknown") for i in diff)
    receipt.update(counts=counts, pid_spans=hits, coff=coff,
                   classified="unknown" not in counts and all(counts[n] for n in CATALOG))
    return receipt


def audit(dist, pid, directory, arm):
    base = dist / "internal"
    plan = base / (STEM + ".source-plan.json")
    refs = parse(plan.read_bytes())["modules"]
    env = directory / "module-environment.json"
    rows = parse(env.read_bytes())["modules"]
    assert len(rows) == 36 and all(x["compiled"] for x in rows)
    assert {x["module"] for x in rows if x["catalog_authenticated"]} == CATALOG.keys()
    assert {k for k, v in refs.items() if v["provider"] == "cpython_source"} == CATALOG.keys()
    files, facts = catalog_files()
    live = base / "compiler-sources" / VERSION
    members = {str(f.relative_to(live)): f.read_bytes() for f in live.rglob("*") if f.is_file()}
    assert files == members and not list(dist.rglob("*.pyc"))
    assert set(dist.rglob("*.py")) == {live / path for path in CATALOG.values()}
    candidate = dist.parent / f".ryupy-cpython-jit-{pid}-0"
    assert not candidate.exists()
    for name, path in CATALOG.items():
        ref = refs[name]
        assert ref["provenance_authorized"] and ref["catalog"] == facts[name]
        assert ref["source"] == str(candidate / "compiler-sources" / VERSION / path)
    meta = decode(base / (STEM + ".dll"))
    hits = positions(meta, dist.parent, pid)
    result = dict(source_plan=sha(plan), environment=sha(env), producer=pid,
                  streams={k: digest(meta["b"][i:i + n]) for k, (i, n) in meta["streams"].items()},
                  runtime=sha(base / DLL), pe=digest(meta["b"]), pid_spans=hits,
                  source={k: digest(v) for k, v in members.items()})
    write_json(arm, result)
    return (meta["b"], meta["pe"] + 8, hits), result


def replay(product, runtime, cwd, env, expected):
    # 复制 A，单独换 Runtime，任何附带变更均拒绝。此对照不代替独立发射。
    cwd.mkdir()
    copy = cwd / "app"
    shutil.copytree(product, copy)
    before = snapshot(product)[0]
    base = copy / "internal"
    shutil.copyfile(runtime, base / DLL)
    before["internal/" + DLL] = sha(runtime)
    assert snapshot(copy)[0] == before
    trace = cwd / "host.trace"
    clean = dict(env, PATH="", PYTHONHOME="/missing", PYTHONPATH="/missing")
    for mode in (dict(clean, DOTNET_HOST_TRACE="1", DOTNET_HOST_TRACEFILE=str(trace)), clean):
        proc = subprocess.run([copy / STEM], cwd=cwd, env=mode, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=60)
        assert (proc.returncode, proc.stdout, proc.stderr) == (0, expected, b"")
    paths = trace.read_bytes()
    assert all(os.fsencode(base / f) in paths for f in (DLL, STEM + ".dll"))
    assert b"libpython" not in paths.lower() and snapshot(copy)[0] == before
    return dict(pe=sha(base / (STEM + ".dll")), runtime=sha(base / DLL), host=sha(trace),
                exit=proc.returncode, stdout=digest(proc.stdout), stderr=digest(proc.stderr))


def main(tmp):
    assert ROOT == Path.cwd() and sys.version_info[:3] == (3, 12, 13)
    assert not any(k.startswith("RYUPY_") or k.lower() == "experimentaltextcoordinates" for k in os.environ)
    out = tmp / "path-receipts"
    _, projects = load_inputs(ROOT)
    project, = [p for p in projects if p["id"] == "markdown"]
    entry = ROOT / "tests/projects" / project["entry"]
    assert entry.stem == STEM
    lock, = [x.split("\t") for x in LOCK.read_text().splitlines() if x.startswith("markdown\t")]
    assert lock[1] == "3.5.2" and lock[4].startswith("https://files.pythonhosted.org/")
    archive = STORE / "_dist" / lock[2]
    archive.parent.mkdir(parents=True, exist_ok=True)
    assert download(lock[4], archive) == lock[3]
    extract(archive, STORE / "markdown-3.5.2")
    sources, paths = audit_sources(ROOT, STORE, [project])
    python = Path(sys.executable).resolve()
    env = {k: os.environ[k] for k in ("PATH", "HOME", "USER", "DOTNET_ROOT", "TMPDIR") if k in os.environ}
    env.update(PYTHON=str(python), PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", PYTHON_COLORS="0",
               DOTNET=str(Path(shutil.which("dotnet")).resolve()), NO_COLOR="1")
    cp = subprocess.run([python, "-S", "-B", entry], cwd=tmp, env=dict(env, PYTHONPATH=os.pathsep.join(paths)),
                        stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=True)
    assert cp.stdout and not cp.stderr
    info = dict(head=os.environ["GITHUB_SHA"], entry=sha(entry), projects=sha(RUNNER), python=sha(python),
                sdist=sha(archive), cp=digest(cp.stdout), sdk="10.0.403", promotion=False, timing=False)
    write_json(out / "tools.json", info)
    current = tmp / "current/markdown/native"
    current.parent.mkdir(parents=True)
    oracle = dict(entry=str(entry), exit=0, stdout=cp.stdout, stderr=cp.stderr)
    inputs, deployed, records = [], {}, {}
    for arm in "AB":
        trx = tmp / (arm + ".trx")
        guard, = ET.parse(trx).findall(".//{*}UnitTestResult")
        assert guard.attrib["testName"].endswith(".EncodedCodePointsAreDecodedBeforeProjection")
        assert guard.attrib["outcome"] == "Passed"
        rt = tmp / ("runtime-" + arm) / "bin/RyuPy.Runtime/release" / DLL
        run_id = uuid.uuid4().hex
        assert not current.exists()
        args = [RUNNER, "--only", "markdown", "--source-store", STORE, "--out-dir", current, "--run-id", run_id]
        with subprocess.Popen(args, cwd=ROOT, env=dict(env, RYUPY_RUNTIME_DIR=str(rt.parent)),
                              stdin=subprocess.DEVNULL) as child:
            try:
                assert child.wait(timeout=120) == 0
            except subprocess.TimeoutExpired:
                child.kill()
                raise
        row = parse((current / "projects.jsonl").read_bytes())
        d = current / "markdown"
        validate_result(row, project, run_id, d, oracle, rt.read_bytes())
        assert row["status"] == "native" and (d / "cpython.stdout").read_bytes() == cp.stdout
        assert not (d / "cpython.stderr").read_bytes() and not (d / "compile.diagnostics.txt").read_bytes()
        dist = d / "jit-product"
        write_json(out / (arm + "-build.json"), dict(producer=child.pid, guard=sha(trx), runtime=sha(rt),
                   pe=sha(dist / "internal" / (STEM + ".dll")), stdout=sha(d / "jit.stdout"),
                   stderr=sha(d / "jit.stderr"), exit=row["run_exit"]))
        data, record = audit(dist, child.pid, d, out / (arm + ".json"))
        inputs.append(data)
        records[arm] = record
        deployed[arm] = (dist.rename(tmp / ("dist-" + arm)), rt)
        shutil.rmtree(current)
        assert not current.exists()
    assert records["A"]["producer"] != records["B"]["producer"]
    assert records["A"]["environment"] == records["B"]["environment"]
    assert records["A"]["runtime"] != records["B"]["runtime"]
    assert records["A"]["environment"] == "dbe68e12a9e8c811cd122b0e7dc4714e26620370e5f5df6bbb3dcec71226b622"
    difference = classify(*inputs)
    write_json(out / "comparison.json", difference)
    print("原 PE 诊断，不是等价放行", difference, flush=True)
    for arm in "AB":
        proof = replay(deployed["A"][0], deployed[arm][1], tmp / "reuse", env, cp.stdout)
        assert proof["pe"] == records["A"]["pe"] and proof["runtime"] == records[arm]["runtime"]
        write_json(out / ("reuse-" + arm + ".json"), proof)
        shutil.rmtree(tmp / "reuse")
    assert sources == audit_sources(ROOT, STORE, [project])[0] and info["projects"] == sha(RUNNER)
    assert not difference["strict"] and difference["classified"]
    print("只识别了差异并重放同 PE；独立 PE 严格门仍拒绝，不得宣称已通过。")


if __name__ == "__main__":
    main(Path(os.environ["RUNNER_TEMP"]).resolve(strict=True))
