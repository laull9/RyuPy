"""对照两个固定 CP，候选必须测试去源码搬迁的实际 OneFile；失败合同与正例分开。"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import run_projects_onefile as gate


def extract(archive, digest, prefix, destination):
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == digest
    with tarfile.open(archive) as source:
        for entry in source:
            if not entry.name.startswith(prefix) or not entry.isfile():
                continue
            relative = Path(entry.name.removeprefix(prefix))
            assert not relative.is_absolute() and ".." not in relative.parts
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(entry) as stream, target.open("wb") as file:
                shutil.copyfileobj(stream, file)


def main():
    p = argparse.ArgumentParser()
    for key in ("cli", "cp39", "toml", "click", "evidence"):
        p.add_argument("--" + key, required=True, type=lambda s: Path(s).resolve())
    p.add_argument("--stock", action="store_true")
    o = p.parse_args()
    assert sys.version_info[:3] == (3, 12, 13)
    assert subprocess.check_output([o.cp39, "-V"]).strip() == b"Python 3.9.25"
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT", "TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    control = b"a\nrejected opaque cookie\nb\nrejected subclass\nrejected encoding\n"
    for case in (("main",) if o.stock else ("main", "control", "toml_consumer", "click_sample")):
        evidence = o.evidence / case / "evidence"
        evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entry = root / "main.py"
            if case == "click_sample":
                extract(o.click, "ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de", "click-8.1.7/src/click/", root / "click")
                shutil.copyfile(ROOT / "tests/projects/entries/click_sample.py", entry)
            else:
                shutil.copyfile(HERE / (case + ".py"), entry)
            if case == "toml_consumer":
                extract(o.toml, "b3bda1d108d5dd99f4a20d24d9c348e91c4db7ab1b749200bded2f839ccbe68f", "toml-0.10.2/toml/", root / "toml")
            args = ["-IBS", "-c", "import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')", root, entry]
            primary, alt = [subprocess.run([py, *args], cwd=root, env=env, capture_output=True, timeout=40) for py in (sys.executable, o.cp39)]
            assert primary.returncode == alt.returncode == 0 and primary.stdout == alt.stdout and primary.stdout
            assert not primary.stderr and not alt.stderr
            (evidence / "cp.stdout").write_bytes(primary.stdout)
            expected = control if case == "control" else primary.stdout
            if case == "control":
                assert primary.stdout == b"a\n1\nb\nTrue\nascii\n"
            for pic in ("0", "1"):
                arm = "jit" + pic
                row = gate.run_process([o.cli, "--native", "run", entry], root, dict(env, RYUPY_PIC=pic), evidence / arm, 120, evidence, check=False)
                out, err = gate.streams(evidence, arm)
                if o.stock:
                    assert not row["failure"] and row["exit"] == 1 and not out and b"construction of _io.TextIOWrapper is not supported" in err, (row,out,err)
                elif case == "click_sample":
                    assert not row["failure"] and row["exit"] == 1 and not out and b"runtime bases currently require an ordinary user class" in err, (row,out,err)
                else:
                    assert not row["failure"] and row["exit"] == 0 and (out, err) == (expected, b""), (row,out,err)
            if o.stock:
                continue
            row, binary = gate.build(o.cli, entry, [], root / "build", evidence, env)
            assert binary is not None, (case,row,gate.streams(evidence, "build"))
            row, streams = gate.relocate(binary, root, evidence)
            if case == "click_sample":
                assert not row["failure"] and row["exit"] == 1 and not streams[0] and b"runtime bases currently require an ordinary user class" in streams[1], (row,streams)
            else:
                assert not row["failure"] and row["exit"] == 0 and streams == (expected, b""), (case,row,streams)
            print(case, "真实 JIT/搬迁 OneFile", "保守拒绝" if case in ("control", "click_sample") else "双 CP 一致", flush=True)


if __name__ == "__main__":
    main()
