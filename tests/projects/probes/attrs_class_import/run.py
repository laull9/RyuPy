"""独立核对真包阻断、原条件分支、类体作用域和加载失败。绝不向项目兼容率写结果。"""
from pathlib import Path
import os
import re
import subprocess
import shutil
import sys
import tempfile
import traceback

assert __debug__ and sys.version_info[:3] == (3, 12, 13)
sys.path.insert(0, str(Path.cwd() / "tests"))
import fetch_projects as fetch
import run_projects_onefile as gate

T = Path(os.environ["RUNNER_TEMP"])
HERE = Path(__file__).resolve().parent
LOG = T / "logs"
STORE = T / "store"
ARCHIVE = "attrs-23.2.0.tar.gz"
CP = [T / version / "bin/python" for version in ("3.9.25", "3.12.13")]
ENV = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT") if k in os.environ}
ENV.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
           DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
assert gate.ROOT == T / "B"
_, rows = gate.load_inputs(gate.ROOT)
PROJECT, = [p for p in rows if p["id"] == "attrs"]
ENTRY = gate.ROOT / "tests/projects" / PROJECT["entry"]
assert gate.sha256(ENTRY) == "60d381f0618f73918588f70355992688335a039b2561afbe505f7902ef9411d5"
assert gate.sha256(fetch.LOCK) == "108a09f5f7d506e2dc4cb5157dc51b0c3e1891334ebfaa20ae0ad9800fe34f78"
INPUTS = T / "inputs"
CASES = ("original", "branch", "namespace", "discovery", "rollback")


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
    _, paths = gate.audit_sources(gate.ROOT, STORE, [PROJECT])
    shutil.copytree(HERE / "inputs", INPUTS)
    for tag, python in zip(("39", "312"), CP):
        excerpt = T / ("branch" + tag + ".py")
        subprocess.run([python, "-IBS", HERE / "oracle.py", path, excerpt], check=True, timeout=60)
        assert gate.sha256(excerpt) == "6b1281e0381c3231e64248b3fa3b9638cef0c0d1826ee515f2c6fe3a791bc60d"
    shutil.copyfile(T / "branch312.py", INPUTS / "branch.py")
    for name in CASES:
        proof = LOG / "cp" / name
        proof.mkdir(parents=True)
        entry = ENTRY if name == "original" else INPUTS / (name + ".py")
        for tag, python in zip(("cp39", "cp312"), CP):
            env = dict(ENV, PYTHONHASHSEED="0")
            if name == "original":
                env["PYTHONPATH"] = os.pathsep.join(paths)
            gate.run_process([python, "-SB", entry], proof, env, proof / tag, 60, proof)
        a, b = (gate.streams(proof, tag) for tag in ("cp39", "cp312"))
        assert a[0] and not a[1] and b[0] and not b[1]
        if name == "branch":
            assert a[0] == b"False False\n" and b[0] == b"True True\n"
        else:
            assert a == b
        print("CP", name, gate.sha256(entry), a[0], b[0], flush=True)


def original(arm, cli, proof):
    _, paths = gate.audit_sources(gate.ROOT, STORE, [PROJECT])
    with tempfile.TemporaryDirectory(dir=proof.parent) as directory:
        work = Path(directory)
        entry = work / ENTRY.name
        shutil.copyfile(ENTRY, entry)
        jit = gate.run_process([cli, "--native", "run", "-I", *paths, entry],
                               work, ENV, proof / "jit", 120, proof, check=False)
        assert gate.sha256(entry) == gate.sha256(ENTRY)
    row = gate.run_case(cli, CP[1], STORE, ENV, PROJECT, {("attrs", "23.2.0"): ARCHIVE},
                        proof.parent / "onefile")
    evidence = proof.parent / "onefile/evidence"
    gate.audit_sources(gate.ROOT, STORE, [PROJECT])
    assert gate.streams(evidence, "cp") == gate.streams(LOG / "cp/original", "cp312")
    assert not jit["failure"] and jit["exit"] == 1 and row["status"] == "unsupported", row
    expected = [
        ("推导式暂不支持出现在此位置", "2793:13"),
        ("内建名称 `compile` 尚未实现", "317:16"),
        ("内建名称 `eval` 尚未实现", "318:5"),
    ]
    if arm == "off":
        expected.insert(0, ("类体内暂不支持：类体内暂不支持该语句", "803:9"))
    for raw in (gate.streams(proof, "jit")[1], gate.streams(evidence, "build")[1]):
        seen = re.findall(r"(?m)^\[E0100\] Error: (.+)\n[^\n]*?/attr/_make\.py:(\d+:\d+)", raw.decode())
        print(arm, "原包阻断，未通过", seen, flush=True)
        assert seen == expected and len(gate.DIAGNOSTIC.findall(raw)) == len(expected)


def entrypoint(arm, cli, case, proof):
    with tempfile.TemporaryDirectory(dir=proof.parent) as directory:
        work = Path(directory)
        entry = work / (case + ".py")
        shutil.copyfile(INPUTS / entry.name, entry)
        if case in ("discovery", "rollback"):
            shutil.copyfile(INPUTS / "edge_local.py", work / "edge_local.py")
        jit = gate.run_process([cli, "--native", "run", entry], work, ENV, proof / "jit",
                               120, proof, check=False)
        out, err = gate.streams(proof, "jit")
        print(arm, case, "JIT", jit["exit"], out, err[-420:], flush=True)
        assert not jit["failure"] and gate.sha256(entry) == gate.sha256(INPUTS / entry.name)
        if arm == "off":
            assert jit["exit"] == 1 and "[E0100] Error: 类体内暂不支持".encode() in err
            if case == "branch":
                assert b"branch.py:803:9" in err
            return
    # 不让 JIT 的缓存或源码进入搬迁对照。
    with tempfile.TemporaryDirectory(dir=proof.parent) as directory:
        work = Path(directory)
        entry = work / (case + ".py")
        shutil.copyfile(INPUTS / entry.name, entry)
        if case in ("discovery", "rollback"):
            shutil.copyfile(INPUTS / "edge_local.py", work / "edge_local.py")
        row, binary = gate.build(cli, entry, [], work / "build", proof, ENV)
        assert binary is not None and gate.sha256(entry) == gate.sha256(INPUTS / entry.name), row
        result, actual = gate.relocate(binary, work, proof)
    print(arm, case, "OneFile", result["exit"], actual[0], actual[1][-420:], flush=True)
    for state, streams in ((jit, (out, err)), (result, actual)):
        if case == "branch":
            # 无原生 abc：确认为真实导入失败，绝不把缺失模块标为成功。
            assert not state["failure"] and state["exit"] == 1 and not streams[0]
            assert streams[1].rstrip().splitlines()[-1] == b"ModuleNotFoundError: No module named 'abc'"
            frames = re.findall(rb'File ".*?branch\.py", line (\d+)', streams[1])
            print("真实 abc 缺失，非兼容通过；帧行号", frames)
            if frames:
                assert frames[-1] == b"803"
        else:
            assert gate.execution_status(state, gate.streams(LOG / "cp" / case, "cp312"), streams) == "native"


def check(arm):
    assert arm in ("off", "on")
    cli = (T / "off" if arm == "off" else gate.ROOT / "target") / "release/ryupy"
    failures = []
    for case in CASES:
        proof = LOG / arm / case / "evidence"
        proof.mkdir(parents=True)
        try:
            if case == "original":
                original(arm, cli, proof)
            else:
                entrypoint(arm, cli, case, proof)
        except Exception:
            traceback.print_exc()
            failures.append(case)
    if failures:
        raise ValueError(failures)


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare()
    else:
        check(sys.argv[1])
