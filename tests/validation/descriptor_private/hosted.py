"""Stdout descriptor subset. Frozen A must reject; both retain known file/gzip errors."""
from hashlib import sha256
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.cwd() / "tests"))
import run_projects_onefile as gate

ROOT = gate.ROOT
CASES = {
    HERE / "descriptor.py": ("36bae5a9bbb7349149b8e2f9d0bad98a9ada99459208367a1fc20692b87a8008",
                             "354241d92ae32ada2b37c93f397023fd7cb38c2d44e1413f857934e8f3b6a2fe"),
    HERE / "reference.py": ("6c4ff6362f17959a5798d013b1860c2f79daff56fbb83c3b633ca2d34978eabe",
                            "b3b086ba19c4d988e3bd5f7624236e4f03bc9bbc3e2ef2ec0e044f04e3c85df2"),
    ROOT / "tests/validation/standard_stream/writer_supported.py": (
        "46ab19f2f259872fec9a1af8877f4719bf3d45dc9086476ece861cbcfd1b2617",
        "e137691759aa3009fd20cd256b4ce9806d3b2cf82193b9b6977ae04fbb91e117"),
}


def oracle(commands, entry, evidence, output_hash):
    env = {"LC_ALL": "C.UTF-8", "PATH": "", "PYTHONIOENCODING": "utf-8:strict"}
    samples = []
    for arm, python in zip(("cp39", "cp312"), commands, strict=True):
        with tempfile.TemporaryDirectory(dir=entry.parent) as cwd:
            gate.run_process([python, "-BS", entry], Path(cwd), env, evidence / arm, 30, evidence)
        out, err = gate.streams(evidence, arm)
        if err or sha256(out).hexdigest() != output_hash:
            raise ValueError((arm, err[-500:]))
        samples.append((out, err))
    if samples[0] != samples[1]:
        raise ValueError("CPython streams differ")
    return samples[0]


def check(source, digest, cli, commands, env, case, lane, output_hash):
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
        gate.write_json(evidence / "input.json", {"source": str(source.name), "sha256": digest})
        cp = oracle(commands, entry, evidence, output_hash)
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
        if result["failure"] or not result["raw_streams_complete"]:
            raise ValueError((arm, result))
        if lane == "A" and source.name == "descriptor.py":
            # b714 emits no traceback here (artifact 16658600285). Require the entire
            # stderr, not a suffix or a claimed source frame; the input is pinned above.
            missing = b"AttributeError: type object 'TextIOWrapper' has no attribute 'write'\n"
            if result["exit"] != 1 or actual != (b"", missing):
                raise ValueError((arm, result, actual[0][:100], actual[1][-500:]))
            print(lane, arm, "descriptor missing (unframed negative)", sha256(actual[1]).hexdigest(), flush=True)
            continue
        expected = cp
        if source.name == "reference.py":
            expected = ((HERE / "frozen-clr.txt").read_bytes(), b"")
            if expected == cp or sha256(expected[0]).hexdigest() != "24ce446396441f59faa2cacdfd6fc192c95b03ad08d17f7713a497c37b2ee7b3":
                raise ValueError("file/gzip control is intentionally incompatible")
        if result["exit"] != 0 or actual != expected:
            raise ValueError((lane, arm, result, actual[0][:100], actual[1][-500:]))
        print(lane, source.stem, arm, "CP parity" if expected == cp else "known INCOMPATIBLE",
              sha256(actual[0]).hexdigest(), flush=True)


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
    lane = sys.argv[3]
    if lane not in ("A", "B") or ROOT.resolve().name != lane:
        raise ValueError("wrong lane")
    for source, (digest, output_hash) in CASES.items():
        name = source.name
        try:
            check(source, digest, cli, commands, env, output / source.stem, lane, output_hash)
        except Exception as error:
            failures.append(name)
            print(name, repr(error), file=sys.stderr, flush=True)
    if failures:
        raise SystemExit(f"invalid controls: {failures}")


if __name__ == "__main__":
    main()
