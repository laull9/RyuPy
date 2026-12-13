"""双 CPython 记录版本差集；原生 JIT 和搬迁单文件对照固定 Unicode 15。"""
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
import sys
import tempfile

import run_projects_onefile as gate

ROOT = gate.ROOT
CASES = {
    "e2e/phase3/identifier_method.py": "54159cc58c4d7492db113f8a0c385dd306468058cfc699aa3738f8976c0da2f2",
    "projects/probes/identifier_table.py": "80d8b50a630e166929d622350c75a92f517e4a5d354181b28dad98e89ab96335",
}
EXPECTED = {
    "cp39": "07021dcea226264c9bea19dc876286076444755ec1dba41fc6f6f7f3a730d1a2",
    "cp312": "415c1b56a683698fb68b0a0c8eb9a6a23ee96292b3e044697eed9efce7d4c350",
}


def oracle(commands, entry, env, evidence):
    samples = []
    for arm, python in zip(EXPECTED, commands, strict=True):
        gate.run_process([python, "-EBS", entry], entry.parent, env, evidence / arm, 30, evidence)
        out, err = gate.streams(evidence, arm)
        if not out or err:
            raise ValueError((arm, err[-500:]))
        if entry.stem == "identifier_table":
            rows = out.split(b"\n")
            if len(rows) != 4353 or rows[-1] or any(len(row) != 256 for row in rows[:-1]):
                raise ValueError("invalid table shape")
            data = bytes(n - 48 for n in b"".join(rows))
            if sha256(data).hexdigest() != EXPECTED[arm]:
                raise ValueError("unexpected Unicode version")
            samples.append(data)
        else:
            samples.append(out)
    if entry.stem == "identifier_table":
        delta = Counter(zip(*samples))
        if delta != {(0, 0): 974649, (3, 3): 131460, (1, 1): 2955, (0, 3): 4863, (0, 1): 185}:
            raise ValueError(delta)
        print("UCD13 -> UCD15", delta, flush=True)
    elif samples[0] != samples[1] or sha256(samples[0]).hexdigest() != "a7f9d1530dc6c41f16ac13e3baecfbd996f0be0a7b90204b40f95dec60211a5c":
        raise ValueError("portable CPython streams differ")
    return out, err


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
        cp = oracle(commands, entry, env, evidence)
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
        if result["exit"] != 0 or result["failure"] or actual != cp:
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
