"""验证空字典 get 的哈希、重入与异常。仅公开原生路径，不借助 Python 回退。"""
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import run_projects_onefile as gate

SOURCE = "345c6c82e81906cd063e84015683fab3f8fc4a66de3400f2150939d6ed386fa7"
EXPECTED = "54d91f965761a5ebb79859c867c5790e58f7831a91bda1d8522f4cfeaab3e06c"


def oracle(commands, entry, evidence):
    env = {"LC_ALL": "C.UTF-8", "PATH": ""}
    result = []
    for arm, python in zip(("cp39", "cp312"), commands, strict=True):
        with tempfile.TemporaryDirectory(dir=entry.parent) as cwd:
            gate.run_process([python, "-IBS", entry], Path(cwd), env, evidence / arm, 30, evidence)
        result.append(gate.streams(evidence, arm))
        if result[-1][1] or gate.sha256(evidence / (arm + ".stdout")) != EXPECTED:
            raise ValueError(arm)
    if result[0] != result[1]:
        raise ValueError("CPython streams differ")
    return result[0]


def main():
    commands = (Path(sys.argv[1]).resolve(), Path(sys.executable).resolve())
    output = Path(sys.argv[2]).resolve()
    if output.is_relative_to(gate.ROOT) or gate.host_rid() != "linux-x64":
        raise ValueError("expected isolated Linux x64 workspace")
    output.mkdir()
    evidence = output / "evidence"
    evidence.mkdir()
    source = HERE / "fresh.py"
    cli = gate.ROOT / "target/release/ryupy"
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    with tempfile.TemporaryDirectory(dir=output) as temp:
        work = Path(temp)
        entry = work / source.name
        entry.write_bytes(source.read_bytes())
        if gate.sha256(entry) != SOURCE:
            raise ValueError("input changed")
        cp = oracle(commands, entry, evidence)
        jit = gate.run_process([cli, "--native", "run", entry], work, env,
                               evidence / "jit", 120, evidence, check=False)
        runtime, = gate.ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
        dlls = list((work / "__pycache__" / entry.stem).rglob("RyuPy.Runtime.dll"))
        correct = bool(dlls) and all(gate.sha256(p) == gate.sha256(runtime) for p in dlls)
        if gate.sha256(entry) != SOURCE:
            raise ValueError("JIT changed input")
        row, binary = gate.build(cli, entry, [], work / "out", evidence, env)
        if binary is None or gate.sha256(entry) != SOURCE:
            raise ValueError(row)
        gate.write_json(evidence / "identity.json", dict(row, source=SOURCE, cli=gate.sha256(cli),
                        runtime=gate.sha256(runtime), jit_verified=correct, onefile=gate.sha256(binary)))
        native, streams = gate.relocate(binary, work, evidence)
    if not correct or gate.sha256(source) != SOURCE:
        raise ValueError("JIT runtime or source mismatch")
    for arm, result, actual in (("jit", jit, gate.streams(evidence, "jit")), ("native", native, streams)):
        if result["exit"] != 0 or result["failure"] or not result["raw_streams_complete"] or actual != cp:
            raise ValueError((arm, result, actual[0][:500], actual[1][-500:]))
        print(arm, EXPECTED, flush=True)


if __name__ == "__main__":
    main()
