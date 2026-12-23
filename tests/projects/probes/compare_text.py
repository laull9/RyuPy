"""原样入口 A/B。这里只看第一个阻断；不产生项目门禁行，也不归类为支持。"""
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path.cwd() / "tests"))
import run_projects_onefile as gate
import fetch_projects as fetch

TEMP = Path(os.environ["RUNNER_TEMP"])
OUT = TEMP / "logs"
STORE = TEMP / "store"
ARCHIVE = "click-8.1.7.tar.gz"
FIRST = b"NotImplementedError: runtime bases currently require an ordinary user class;"
FRAME = re.compile(rb'File "(?:[^"]*/)?(core|types|_compat)\.py", line (\d+), in ')
LINES = {b"core": 16, b"types": 9, b"_compat": 52}


def diagnose(arm, result, streams, cp):
    out, err = streams
    if result["failure"] or result["exit"] not in (0, 1):
        raise RuntimeError(result)
    if arm == "B" and not result["exit"] and streams == cp:
        return "入口双流相同，非完整生命周期通过"
    frames = [(name, int(number)) for name, number in FRAME.findall(err)]
    if not result["exit"] or not frames or not err.startswith(b"Traceback (most recent call last):"):
        raise RuntimeError(("missing Python failure", result, err[-500:]))
    last = err.rstrip().splitlines()[-1]
    if arm == "A":
        if frames[-1] != (b"_compat", 52) or not last.startswith(FIRST):
            raise RuntimeError(("unexpected baseline", frames, last))
    elif ((b"_compat", 52) in frames or not any(line > LINES[name] for name, line in frames)
          or not re.fullmatch(rb"[A-Za-z]+Error: .+", last)):
        raise RuntimeError(("unproved advance", frames, last))
    return str((frames, last))


def prepare():
    _, projects = gate.load_inputs(gate.ROOT)
    project, = [row for row in projects if row["id"] == "click"]
    entry = gate.ROOT / "tests/projects" / project["entry"]
    if gate.sha256(entry) != "24188f49ee6c51fc3fec0e9e0eb295ba5163005fcb9c46f61d9df6bea1667eb9":
        raise ValueError("entry")
    archive = STORE / "_dist" / ARCHIVE
    if sys.argv[1] == "fetch":
        archive.parent.mkdir(parents=True)
        row, = [line for line in fetch.LOCK.read_text().splitlines() if line.startswith("click\t8.1.7\t")]
        if fetch.download(row.split("\t")[-1], archive) != row.split("\t")[3]:
            raise ValueError("archive")
        fetch.extract(archive, STORE / "click-8.1.7")
    _, paths = gate.audit_sources(gate.ROOT, STORE, [project])
    return project, entry, paths


def run(arm, project, entry, paths):
    work = OUT / arm
    work.mkdir()
    cli = gate.ROOT / "target/release/ryupy"
    env = {key: os.environ[key] for key in ("HOME", "PATH", "DOTNET_ROOT") if key in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    python = Path(sys.executable).resolve()
    gate.run_process([python, "-SB", entry], work, dict(env, PYTHONPATH=os.pathsep.join(paths)),
                     work / "cp", 60, work)
    cp = gate.streams(work, "cp")
    jit = gate.run_process([cli, "--native", "run", "-I", *paths, entry], work, env,
                           work / "jit", 120, work, check=False)
    runtime, = gate.ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
    deployed = list((entry.parent / "__pycache__" / entry.stem).rglob("RyuPy.Runtime.dll"))
    if not deployed or any(gate.sha256(dll) != gate.sha256(runtime) for dll in deployed):
        raise RuntimeError("wrong JIT runtime")
    case = work / "onefile"
    row = gate.run_case(cli, python, STORE, env, project, {("click", "8.1.7"): ARCHIVE}, case)
    print(arm, "OneFile", row, flush=True)
    evidence = case / "evidence"
    gate.audit_sources(gate.ROOT, STORE, [project])
    if cp != gate.streams(evidence, "cp") or (arm == "B" and cp != gate.streams(OUT / "A", "cp")):
        raise RuntimeError("CPython streams differ")
    print(arm, "JIT", diagnose(arm, jit, gate.streams(work, "jit"), cp), flush=True)
    if row["status"] not in ("native", "runtime-error"):
        raise RuntimeError(row)
    print(arm, "OneFile", diagnose(arm, {"exit": row["runtime_exit"], "failure": None},
                                   gate.streams(evidence, "native"), cp), flush=True)


if __name__ == "__main__":
    inputs = prepare()
    if sys.argv[1] in ("A", "B"):
        run(sys.argv[1], *inputs)
