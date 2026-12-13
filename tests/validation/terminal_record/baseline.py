"""A: 未注入运行时，固定最小入口缺失的唯一属性。保留两种形态的原始证据。"""
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.cwd() / "tests"))
import run_projects_onefile as gate

INPUT = "6fb6d2a48d1a7647b93f5ebe0edc3cdaba40b1a3055d4f7add5aa244c1c7c8a4"
CP = (b"os.terminal_size(columns=91, lines=37)\n", b"")
DENIED = (b"", b'Traceback (most recent call last):\n  File "terminal_absent.py", line 3, in <module>\n'
          b"AttributeError: module 'shutil' has no attribute 'get_terminal_size'\n")


def require(check, detail):
    if not check:
        raise ValueError(detail)


def main():
    temp = Path(os.environ["RUNNER_TEMP"]).resolve()
    require(gate.ROOT == temp / "A" and gate.host_rid() == "linux-x64", "private A required")
    require(sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13), sys.version)
    source = HERE / "terminal_absent.py"
    require(gate.sha256(source) == INPUT, "fixture")
    evidence = temp / "evidence/A/evidence"
    evidence.mkdir(parents=True)
    cli = gate.ROOT / "target/release/ryupy"
    runtime, = gate.ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
    tools = {key: os.environ[key] for key in ("HOME", "PATH", "DOTNET_ROOT") if key in os.environ}
    tools.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
                 DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    with tempfile.TemporaryDirectory(dir=temp) as scratch:
        work = Path(scratch)
        entry = work / source.name
        entry.write_bytes(source.read_bytes())
        gate.run_process([sys.executable, "-EBS", entry], work, {"LC_ALL": "C.UTF-8", "PATH": ""},
                         evidence / "cp", 30, evidence)
        require(gate.streams(evidence, "cp") == CP and gate.sha256(entry) == INPUT, "CP")
        jit = gate.run_process([cli, "--native", "run", entry], work, tools, evidence / "jit", 120, evidence, check=False)
        deployed = list((work / "__pycache__" / entry.stem).rglob("RyuPy.Runtime.dll"))
        matched = bool(deployed) and all(gate.sha256(path) == gate.sha256(runtime) for path in deployed)
        require(gate.sha256(entry) == INPUT, "JIT input")
        row, binary = gate.build(cli, entry, [], work / "dist", evidence, tools)
        require(binary is not None and gate.sha256(entry) == INPUT, row)
        gate.write_json(evidence / "identity.json", dict(row, source=INPUT, jit_verified=matched,
                        onefile=gate.sha256(binary), runtime=gate.sha256(runtime)))
        native, streams = gate.relocate(binary, work, evidence)
    require(matched and gate.sha256(source) == INPUT, "identity")
    for arm, result, actual in (("jit", jit, gate.streams(evidence, "jit")), ("moved", native, streams)):
        require(result["exit"] == 1 and not result["failure"] and result["raw_streams_complete"]
                and actual == DENIED, (arm, result, actual[1][-450:]))
        print("frozen A", arm, "exact shutil.get_terminal_size absence")


if __name__ == "__main__":
    main()
