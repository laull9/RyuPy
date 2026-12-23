"""用本地锁定的 Click sdist 逐进程跑 CPython 对照；不联网、不改项目清单。"""
import hashlib
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
CASES = ("detach", "drop", "ordinary", "close", "fault-detach", "fault-close", "echo")
PREFIX = "click-8.1.7/src/click/"


def oracle(archive):
    rows = (HERE.parent / "lock.tsv").read_text(encoding="utf-8").splitlines()
    row, = (line.split("\t") for line in rows if line.startswith("click\t8.1.7\t"))
    if hashlib.sha256(archive.read_bytes()).hexdigest() != row[3]:
        raise ValueError("Click archive SHA256 does not match lock.tsv")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        package = root / "click"
        package.mkdir()
        with tarfile.open(archive, "r:gz") as src:
            for entry in src:
                if not entry.name.startswith(PREFIX) or not entry.name.endswith(".py"):
                    continue
                name = entry.name[len(PREFIX):]
                if not entry.isfile() or Path(name).name != name:
                    raise ValueError(entry.name)
                (package / name).write_bytes(src.extractfile(entry).read())
        if not (package / "__init__.py").is_file():
            raise ValueError("missing click package")
        probe = root / "click_text_lifecycle.py"
        probe.write_bytes((HERE / probe.name).read_bytes())
        for case in CASES:
            # -E -S 隔离用户环境和 site；脚本所在目录只含锁定包及探针。
            run = subprocess.run(
                [sys.executable, "-EBS", str(probe), case],
                cwd=root, capture_output=True, timeout=15,
            )
            if run.returncode or run.stderr or not run.stdout.startswith(case.encode() + b" "):
                raise RuntimeError((case, run.returncode, run.stdout, run.stderr))
            sys.stdout.buffer.write(run.stdout)


if __name__ == "__main__":
    oracle(Path(sys.argv[1]))
