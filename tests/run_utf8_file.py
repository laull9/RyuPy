"""只校验 UTF-8 strict 精确字符串的写入字节和异常 args；不注入临时类声明或 codecs.lookup。"""
from hashlib import sha256
import os
from pathlib import Path
import sys
import tempfile

import run_projects_onefile as gate

ROOT = gate.ROOT
CASES = {"validation/utf8_file/strict.py": "a72041c891845d3ab09f09787d39051bee2e6c2f1340e00bb767d8b5cc609ba9"}


def oracle(commands, entry, evidence):
    env = {"LC_ALL": "C.UTF-8", "PATH": "", "PYTHONIOENCODING": "utf-8:strict"}
    samples = []
    for arm, python in zip(("cp39", "cp312"), commands, strict=True):
        with tempfile.TemporaryDirectory(dir=entry.parent) as cwd:
            gate.run_process([python, "-BS", entry], Path(cwd), env, evidence / arm, 30, evidence)
        out, err = gate.streams(evidence, arm)
        if err or sha256(out).hexdigest() != "13a67eb4dbd17b5e06682bf5162961a440f41cacef9e50cc06aefbd2c0c09b13":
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
        gate.write_json(evidence / "input.json", {"source": str(source.relative_to(ROOT)), "sha256": digest})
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
    if output.is_relative_to(ROOT) or gate.host_rid() != "linux-x64":
        raise ValueError("expected Linux x64 and fresh external output")
    output.mkdir()
    cli = ROOT / "target/release/ryupy"
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    failures = []
    for name, digest in CASES.items():
        try:
            check(ROOT / "tests" / name, digest, cli, commands, env, output / Path(name).stem)
        except Exception as error:
            failures.append(name)
            print(name, repr(error), file=sys.stderr, flush=True)
    if failures:
        raise SystemExit(f"invalid controls: {failures}")


if __name__ == "__main__":
    main()
