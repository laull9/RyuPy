"""在临时副本上做 CP 和托管 JIT 原输入诊断；仅记协议、指纹和探针账本，不评估加速。"""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

ROOT = Path.cwd()
SEEDS = [11, *range(101, 109), *range(201, 265)]
FULL = "0441b551b4a76864790b1ad65f20d54fcc077485dac25bbec4df4b842cb1c17f"
VECTOR = "c5141fc32ba4b069e95127ea854a57a4baaf2ae377a1dd0cd39b1c50a45ccb42"
SOURCE = "b1c52772f8d55477bde7b439956e83f7753a8e797396e0500ed10fa16ed2f36d"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(doc, count, ops, pid, nonce):
    require(doc["error"] is None and doc["pid"] == pid and doc["nonce"] == nonce and
            doc["ops"] is ops and doc["coordinates"] is True, str(doc["error"]) + ": identity")
    rows = doc["rows"]
    require(len(rows) == count and doc["frequency"] > 0 and len({r["tid"] for r in rows}) == 1, "rows")
    for i, row in enumerate(rows):
        require(row["ordinal"] == i and row["markers"] == [1, 4, 4, 4, 1], "markers")
        require(row["ticks"] > 0 and row["bytes"] > 0, "totals")
        cells = row["cells"]
        require({r[0] for r in cells} == {"Envelope", "Build", "Parse", "Sort", "Format"}, "phases")
        require(len({(r[0], r[1]) for r in cells}) == len(cells), "duplicates")
        # report 的唯一根帧在 Envelope 中进入，跨越四段，在 Format 中返回。
        # 只允许此一次跨段；嵌套函数与其它操作仍须在各自段内配平。
        for phase, op, ticks, size, enter, leave, fault in cells:
            crossing = {"Envelope": 1, "Format": -1}.get(phase, 0) if ops and op == "Body" else 0
            require(min(ticks, size, enter, fault) >= 0 and enter - leave == crossing and
                    leave >= fault and (ops or op == "Body"), "cell")
        require(sum(r[4] - r[5] for r in cells) == 0, "unbalanced root")
        if ops:
            require({"Envelope", "Format"} <= {r[0] for r in cells if r[1] == "Body"}, "missing root")
        for col, key in [(2, "ticks"), (3, "bytes")]:
            require(sum(r[col] for r in cells) == row[key], key)


def run(tag, steps, mode):
    out = ROOT / tag
    out.mkdir()
    data = out / "probe.json"
    path = ROOT / "instrumented/internal"
    oracle = ROOT / "app/batch_report.py"
    require(sha(oracle) == SOURCE, "entry")
    dictionary = ROOT / "vector.json"
    require(mode != "cp" or steps == 64 and not dictionary.exists(), "新鲜 CP 基准")
    nonce = secrets.token_hex(16)
    env = {k: v for k, v in os.environ.items() if k in ("DOTNET_ROOT", "PATH", "LC_ALL")}
    env.update(LC_ALL="C.UTF-8", DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    if mode == "cp":
        env.update(PYTHONPATH=os.pathsep.join((ROOT / "paths.txt").read_text().splitlines()[1::2]))
        argv = [Path(sys.executable), "-BS", oracle]
    else:
        argv = [Path(env["DOTNET_ROOT"]) / "dotnet", path / "batch_report.dll"]
    if mode in ("phase", "ops"):
        env.update(RYUPY_BATCH_TRACE=str(data), RYUPY_BATCH_OPS=str(int(mode == "ops")),
                   RYUPY_BATCH_NONCE=nonce)
    receipt = {"argv": list(map(str, argv)), "mode": mode, "nonce": nonce, "seeds": SEEDS[:steps+9]}
    with tempfile.TemporaryDirectory(dir=ROOT) as cwd, (out / "stderr").open("wb") as err:
        with subprocess.Popen(argv, stdin=-1, stdout=-1, stderr=err, cwd=cwd, env=env) as p:
            receipt["pid"] = p.pid
            try:
                require(p.stdout.readline(256) == b"ready\n", "ready")
                if mode != "cp":
                    images = {}
                    for line in Path(f"/proc/{p.pid}/maps").read_text().splitlines():
                        if "libpython" in line.lower():
                            raise ValueError("unexpected CPython")
                        fields = line.split(None, 5)
                        if len(fields) == 6 and fields[5] in (str(path / "batch_report.dll"),
                                                             str(path / "RyuPy.Runtime.dll")):
                            loaded = Path(fields[5])
                            require(loaded.stat().st_ino == int(fields[4]), "inode")
                            images[loaded.name] = sha(loaded)
                    require(len(images) == 2, f"unknown managed images: {images}")
                    receipt["mapped"] = images
                lines = []
                for group in (SEEDS[:1], SEEDS[1:9], SEEDS[9:steps+9]):
                    p.stdin.write(b"".join(b"%d\n" % seed for seed in group))
                    p.stdin.flush()
                    lines += [p.stdout.readline(4096) for _ in group]
                require(not data.exists(), "premature probe output")
                p.stdin.write(b"stop\n")
                p.stdin.close()
                require(p.stdout.read(1) == b"" and p.wait() == 0, "nonzero or extra stdout")
                require(not list(Path(cwd).iterdir()), "unexpected side effect")
            finally:
                if p.poll() is None:
                    p.kill()
    require(not (out / "stderr").stat().st_size, "stderr")
    payload = b"".join(lines)
    receipt["digest"] = hashlib.sha256(payload).hexdigest()
    require(len(lines) == 9 + steps and all(line.endswith(b"\n") for line in lines), "missing lines")
    actual = [hashlib.sha256(b).hexdigest() for b in lines]
    expected = actual if mode == "cp" else json.loads(dictionary.read_bytes())
    require(len(expected) == 73 and hashlib.sha256(b"".join(map(bytes.fromhex, expected))).hexdigest() == VECTOR,
            "frozen reference")
    if mode == "cp":
        dictionary.write_text(json.dumps(expected))
    require(actual == expected[:len(lines)], "response")
    (out / "stdout").write_bytes(payload)
    require(steps < 64 or receipt["digest"] == FULL, "full payload")
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2))
    print(tag, receipt["pid"], receipt.get("mapped", {}), len(lines), receipt["digest"])
    if mode in ("phase", "ops"):
        verify(json.loads(data.read_bytes()), 9 + steps, mode == "ops", p.pid, nonce)
    else:
        require(not data.exists(), "probe unexpectedly present")


if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]), sys.argv[3])
