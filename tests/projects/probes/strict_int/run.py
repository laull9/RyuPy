"""整数子类隔离诊断：分开记录真实源码入口和逐字摘录，绝不写回项目验收表。"""
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

assert __debug__ and sys.version_info[:3] == (3, 12, 13)
sys.path.insert(0, str(Path.cwd() / "tests"))
import fetch_projects as fetch
import run_projects_onefile as gate

TEMP = Path(os.environ["RUNNER_TEMP"])
STORE, LOG = TEMP / "store", TEMP / "logs"
HERE = Path(__file__).resolve().parent
CP = [TEMP / v / "bin/python" for v in ("3.9.25", "3.12.13")]
CLI = gate.ROOT / "target/release/ryupy"
ENV = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT") if k in os.environ}
ENV.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
           DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
ARCHIVE = "attrs-23.2.0.tar.gz"
UNKNOWN = "[E0100] Error: 未知基类 `int`".encode()
_, rows = gate.load_inputs(gate.ROOT)
PROJECT, = [p for p in rows if p["id"] == "attrs"]
ENTRY = gate.ROOT / "tests/projects" / PROJECT["entry"]
assert gate.sha256(ENTRY) == "60d381f0618f73918588f70355992688335a039b2561afbe505f7902ef9411d5"
assert gate.sha256(fetch.LOCK) == "108a09f5f7d506e2dc4cb5157dc51b0c3e1891334ebfaa20ae0ad9800fe34f78"


def prepare():
    row, = [s for s in fetch.LOCK.read_text().splitlines() if s.startswith("attrs\t23.2.0\t")]
    _, _, filename, digest, url = row.split("\t")
    assert filename == ARCHIVE and digest == "935dc3b529c262f6cf76e50877d35a4bd3c1de194fd41f47a2b7ae8f19971f30"
    path = STORE / "_dist" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        assert fetch.download(url, path) == digest
    assert gate.sha256(path) == digest
    fetch.extract(path, STORE / "attrs-23.2.0")
    gate.audit_sources(gate.ROOT, STORE, [PROJECT])
    for py, tag in zip(CP, ("39", "312")):
        for script, args in [
            ("strict_int_source", [path, TEMP / ("cases" + tag)]),
            ("strict_int_trial", []),
            ("attrs_oracle", [path, ENTRY]),
        ]:
            data = subprocess.check_output([py, "-IBS", HERE / (script + ".py"), *args], timeout=60)
            (LOG / (script + tag)).write_bytes(data)
            print(tag, script, data.decode() if script != "strict_int_trial" else len(data.splitlines()))
    assert (LOG / "strict_int_source39").read_bytes() == (LOG / "strict_int_source312").read_bytes()
    assert (LOG / "strict_int_trial39").read_bytes() != (LOG / "strict_int_trial312").read_bytes()
    _, paths = gate.audit_sources(gate.ROOT, STORE, [PROJECT])
    oracle(ENTRY, paths, LOG)


def oracle(entry, paths, evidence):
    env = dict(ENV, PYTHONPATH=os.pathsep.join(paths), PYTHONHASHSEED="0")
    for py, tag in zip(CP, ("cp39", "cp312")):
        gate.run_process([py, "-SB", entry], evidence, env, evidence / tag, 60, evidence)
    result = gate.streams(evidence, "cp39")
    assert result[0] and not result[1] and result == gate.streams(evidence, "cp312")
    return result


def check(arm, name):
    original = name == "original"
    evidence = LOG / arm / name / "evidence"
    evidence.mkdir(parents=True)
    _, roots = gate.audit_sources(gate.ROOT, STORE, [PROJECT])
    paths = roots if original else []
    source = ENTRY if original else TEMP / "cases312" / (name + ".py")
    if name == "dispatch":
        source = HERE / "dispatch.py"
    elif not original:
        assert source.read_bytes() == (TEMP / "cases39" / source.name).read_bytes()
    with tempfile.TemporaryDirectory(dir=evidence.parent) as folder:
        work = Path(folder)
        entry = work / source.name
        shutil.copyfile(source, entry)
        cp = oracle(entry, paths, evidence)
        if original:
            assert cp == gate.streams(LOG, "cp312")
        jit = gate.run_process([CLI, "--native", "run", *(["-I", *paths] if paths else []), entry],
                               work, ENV, evidence / "jit", 120, evidence, check=False)
        assert entry.read_bytes() == source.read_bytes()
        out, err = gate.streams(evidence, "jit")
        print(arm, name, "JIT", jit["exit"], err[:360].decode(errors="replace"), flush=True)
        assert not jit["failure"] and jit["exit"] in (0, 1)
        if original:
            row = gate.run_case(CLI, CP[1], STORE, ENV, PROJECT, {("attrs", "23.2.0"): ARCHIVE},
                                evidence.parent / "whole")
            proof = evidence.parent / "whole/evidence"
            assert gate.streams(proof, "cp") == cp
            build_err = gate.streams(proof, "build")[1]
            print(arm, name, "OneFile", row, build_err[:380].decode(errors="replace"), flush=True)
            gate.audit_sources(gate.ROOT, STORE, [PROJECT])
            # 本轮只修静态槽调用。严格保留后续源码诊断与位置，不能用新的异常替代。
            assert jit["exit"] == 1 and row["status"] == "unsupported"
            expected = [
                ("类体内暂不支持：类体内暂不支持该语句", "803:9"),
                ("推导式暂不支持出现在此位置", "2793:13"),
                ("内建名称 `compile` 尚未实现", "317:16"),
                ("内建名称 `eval` 尚未实现", "318:5"),
            ]
            if arm == "A":
                expected.insert(0, ("未知基类 `int`", "82:25"))
            for raw in (err, build_err):
                pairs = re.findall(r"(?m)^\[E0100\] Error: (.+)\n[^\n]*?/attr/_make\.py:(\d+:\d+)", raw.decode())
                assert pairs == expected and len(gate.DIAGNOSTIC.findall(raw)) == len(expected), pairs
            print("保留阻断，非项目通过：", expected, flush=True)
            return
        if name.startswith("reject_") or (arm == "A" and name != "shadow"):
            assert jit["exit"] == 1 and not out and err.startswith(UNKNOWN)
            if name == "locked":
                assert b"locked.py:82:" in err
            return
        assert jit["exit"] == 0 and (out, err) == cp
        runtime, = gate.ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
        used = list((work / "__pycache__" / entry.stem).rglob("RyuPy.Runtime.dll"))
        assert used and all(gate.sha256(dll) == gate.sha256(runtime) for dll in used)
        if name == "locked":
            row, binary = gate.build(CLI, entry, [], work / "build", evidence, ENV)
            assert binary is not None and entry.read_bytes() == source.read_bytes(), row
            result, actual = gate.relocate(binary, work, evidence)
            assert gate.execution_status(result, cp, actual) == "native", result
            print("仅逐字摘录 OneFile 搬迁双流一致", flush=True)


if __name__ == "__main__":
    arm = sys.argv[1]
    assert arm in ("A", "B", "prepare")
    assert gate.ROOT == TEMP / ("A" if arm == "prepare" else arm)
    if arm == "prepare":
        prepare()
    else:
        failures = []
        cases = sorted(p.stem for p in (TEMP / "cases312").glob("*.py"))
        assert len(cases) == 12 and cases.count("locked") == 1
        for case in ["original", "dispatch", *cases]:
            try:
                check(arm, case)
            except Exception as exc:
                failures.append(case)
                print("FAIL", arm, case, repr(exc), flush=True)
        if failures:
            raise ValueError(failures)
