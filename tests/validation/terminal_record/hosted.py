"""Run only from the private B tree; preserve observations even on mismatch."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(Path.cwd() / "tests")]
from term_matrix import MATRIX, run
import run_projects_onefile as gate

SOURCE = "58c0cc962fff4ddd959d35f89a0ba13e1ea489aef16ecb02fb4ec8cbdbe5b39f"
ORACLE = "38d351ebc36c42ff75f110a63109c7623b7a7e16026d3796fb3fdd5c5278794b"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    temp = Path(os.environ["RUNNER_TEMP"]).resolve()
    evidence = temp / "evidence"
    require(gate.ROOT == temp / "B" and gate.host_rid() == "linux-x64", "B on Linux x64 required")
    require(sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13), sys.version)
    cli = gate.ROOT / "target/release/ryupy"
    runtime, = gate.ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
    source = HERE / "terminal_cli.py"
    require(gate.sha256(source) == SOURCE, "source")
    tools = {key: os.environ[key] for key in ("HOME", "PATH", "DOTNET_ROOT") if key in os.environ}
    tools.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
                 DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    minimal = {"LC_ALL": "C.UTF-8", "PATH": "", "NO_COLOR": "1"}

    def series(name, command, base, cwd):
        rows = []
        for i, (dims, overrides) in enumerate(MATRIX):
            status, out, err = run(command, dims, {**base, **overrides}, cwd, timeout=120)
            stem = evidence / f"{name}-{i:02}"
            stem.with_suffix(".stdout").write_bytes(out)
            stem.with_suffix(".stderr").write_bytes(err)
            gate.write_json(stem.with_suffix(".json"), {"argv": [str(a) for a in command], "stdout_size": dims,
                            "stdin_size": [81, 19], "exit": status, "override": overrides})
            rows.append((status, out, err))
        return rows

    delivery = temp / "搬迁 product"
    delivery.mkdir()
    with tempfile.TemporaryDirectory(dir=temp) as scratch:
        work = Path(scratch)
        entry = work / source.name
        shutil.copy2(source, entry)
        cp = series("cp", [sys.executable, "-EBS", entry], minimal, work)
        require(all(status == 0 and not out and err for status, out, err in cp), cp)
        require(sha256(b"".join(err for _, _, err in cp)).hexdigest() == ORACLE, "CP truth")
        require(gate.sha256(entry) == SOURCE, "CP source")
        jit = series("jit", [cli, "--native", "run", entry], tools, work)
        deployed = list((work / "__pycache__" / entry.stem).rglob("RyuPy.Runtime.dll"))
        matched = bool(deployed) and all(gate.sha256(path) == gate.sha256(runtime) for path in deployed)
        require(gate.sha256(entry) == SOURCE, "JIT source")
        row, binary = gate.build(cli, entry, [], work / "dist", evidence, tools)
        require(binary is not None and gate.sha256(entry) == SOURCE, row)
        executable = delivery / binary.name
        shutil.copy2(binary, executable)
        require(gate.sha256(executable) == gate.sha256(binary), "binary")
        gate.write_json(evidence / "identity.json", dict(row, source=SOURCE, jit_verified=matched,
                        onefile=gate.sha256(binary), runtime=gate.sha256(runtime)))
    require(not work.exists() and list(delivery.iterdir()) == [executable], "not relocated")
    for key in ("HOME", "TMPDIR", "XDG_CACHE_HOME", "cwd"):
        (temp / ("term-" + key)).mkdir()
        if key != "cwd":
            minimal[key] = str(temp / ("term-" + key))
    native = series("moved", [executable], minimal, temp / "term-cwd")
    require(matched and gate.sha256(source) == SOURCE, "identity")
    require(jit == native == cp, "private PTY/pipe results differ; see raw evidence")
    print("private terminal only", len(cp), ORACLE)


if __name__ == "__main__":
    main()
