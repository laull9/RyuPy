"""冻结 B 私验：仅对照共同物理祖先子集，保留单独的不兼容负例。"""
from hashlib import sha256
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.cwd() / "tests"))
import run_projects_onefile as gate

ROOT = gate.ROOT
CASES = {"ancestors.py": "94e7cf83d20a1f47f43515e6eb054b11a8fb79afb4d90c81b4ca70376bd683fc"}


def oracle(commands, entry, evidence):
    env = {"LC_ALL": "C.UTF-8", "PATH": "", "PYTHONIOENCODING": "utf-8:strict"}
    samples = []
    for arm, python in zip(("cp39", "cp312"), commands, strict=True):
        gate.run_process([python, "-BS", entry], entry.parent, env, evidence / arm, 30, evidence)
        out, err = gate.streams(evidence, arm)
        if err or sha256(out).hexdigest() != "c9617f6dc7354573b9499478bb81f83b589ddc54e7c4fe4a6d43e5f7c493c5d0":
            raise ValueError((arm, err[-500:]))
        samples.append((out, err))
    if samples[0] != samples[1]:
        raise ValueError("CPython streams differ")
    return samples[0]


def check(source, digest, cli, commands, env, case):
    evidence = case / "evidence"
    evidence.mkdir(parents=True)
    if gate.sha256(source) != digest:
        raise ValueError("input changed")
    with tempfile.TemporaryDirectory(dir=case) as temp:
        workspace = Path(temp)
        entry = workspace / source.name
        entry.write_bytes(source.read_bytes())
        if gate.sha256(entry) != digest:
            raise ValueError("copy changed")
        gate.write_json(evidence / "input.json", {"source": source.name, "sha256": digest})
        cp = oracle(commands, entry, evidence)
        jit = gate.run_process([cli, "--native", "run", entry], workspace, env,
                               evidence / "jit", 120, evidence, check=False)
        runtime, = ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
        dlls = list((workspace / "__pycache__" / entry.stem).rglob("RyuPy.Runtime.dll"))
        correct = bool(dlls) and all(gate.sha256(p) == gate.sha256(runtime) for p in dlls)
        if gate.sha256(entry) != digest:
            raise ValueError("JIT changed input")
        row, binary = gate.build(cli, entry, [], workspace / "aot", evidence, env)
        if binary is None or gate.sha256(entry) != digest:
            raise ValueError(row)
        gate.write_json(evidence / "build_identity.json", dict(row, runtime=gate.sha256(runtime),
                        jit_verified=correct, onefile=gate.sha256(binary)))
        native, streams = gate.relocate(binary, workspace, evidence)
    if not correct or gate.sha256(source) != digest:
        raise ValueError("JIT runtime or source mismatch")
    for arm, result, actual in (("jit", jit, gate.streams(evidence, "jit")), ("onefile", native, streams)):
        if result["exit"] != 0 or result["failure"] or not result["raw_streams_complete"] or actual != cp:
            raise ValueError((arm, result, actual[0][:100], actual[1][-500:]))
        print(source.stem, arm, sha256(actual[0]).hexdigest(), flush=True)


def main():
    commands = (Path(sys.argv[1]).resolve(), Path(sys.executable).resolve())
    output = Path(sys.argv[2]).resolve()
    if ROOT != Path(os.environ["RUNNER_TEMP"]).resolve() / "B" or output.is_relative_to(ROOT) or gate.host_rid() != "linux-x64":
        raise ValueError("expected Linux x64 and fresh external output")
    output.mkdir()
    cli = ROOT / "target/release/ryupy"
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    failures = []
    for name, digest in CASES.items():
        try:
            check(HERE / name, digest, cli, commands, env, output / Path(name).stem)
        except Exception as error:
            failures.append(name)
            print(name, repr(error), file=sys.stderr, flush=True)
    if failures:
        raise SystemExit(f"invalid controls: {failures}")


if __name__ == "__main__":
    main()
