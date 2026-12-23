"""分别核对公开行为、CPython 所允许而候选明确拒绝的行为、未修改包及搬迁单文件。"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "utf8_buffer"
ROOT = HERE.parents[2]
sys.path.insert(0, str(CORE))
import gate as previous
native = previous.gate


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
    refusal = b"custom refused\n['before', 'after']\ndestructor refused\nflush refused\nassignment refused\ngrandchild refused\nmro refused\ndict refused\n2 True b'ok'\n"
    cp_limits = b"custom permitted\n['before', 'after']\ndestructor permitted\nflush permitted\nassignment permitted\ngrandchild permitted\nmro True\ndict True\n2 True b''\n"
    for case in (("main",) if o.stock else ("main", "limits", "decoder", "toml_consumer", "click")):
        proof = o.evidence / case / "evidence"
        proof.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entry = root / "main.py"
            if case == "toml_consumer":
                previous.extract(o.toml, "b3bda1d108d5dd99f4a20d24d9c348e91c4db7ab1b749200bded2f839ccbe68f", "toml-0.10.2/toml/", root / "toml")
            if case == "click":
                previous.extract(o.click, "ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de", "click-8.1.7/src/click/", root / "click")
            source = CORE / "main.py" if case == "decoder" else ROOT/"tests/projects/entries/click_sample.py" if case == "click" else HERE / (case + ".py")
            shutil.copy2(source, entry)
            args = ["-IBS","-c","import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')",root,entry]
            cp,alt = [subprocess.run([exe, *args], cwd=root, env=env, capture_output=True, timeout=45) for exe in (sys.executable, o.cp39)]
            assert cp.returncode == alt.returncode == 0 and cp.stdout == alt.stdout and cp.stdout and not (cp.stderr or alt.stderr)
            (proof / "cp.stdout").write_bytes(cp.stdout)
            expected = refusal if case == "limits" else cp.stdout
            if case == "limits": assert cp.stdout == cp_limits
            for pic in ("0","1"):
                arm = "jit" + pic
                row = native.run_process([o.cli,"--native","run",entry],root,dict(env,RYUPY_PIC=pic),proof/arm,120,proof,check=False)
                out,err = native.streams(proof, arm)
                if o.stock: assert row["exit"] == 1 and not out and b"runtime bases currently require an ordinary user class" in err, (row,out,err)
                elif case == "click": assert row["exit"] == 1 and not out and b"unsupported native UTF-8 subclass member: __init__" in err, (row,out,err)
                else: assert row["exit"] == 0 and (out,err) == (expected,b""), (case,row,out,err)
                assert not row["failure"]
            if o.stock: continue
            row,binary = native.build(o.cli, entry, [], root/"build", proof, env)
            assert binary is not None, (case,row,native.streams(proof,"build"))
            row,streams = native.relocate(binary, root, proof)
            assert not row["failure"]
            if case == "click": assert row["exit"] == 1 and not streams[0] and b"unsupported native UTF-8 subclass member: __init__" in streams[1], (row,streams)
            else: assert row["exit"] == 0 and streams == (expected,b""), (case,row,streams)
            print(case, "真实双PIC及搬迁OneFile", "保守拒绝" if case in ("limits","click") else "双CP逐字一致", flush=True)


if __name__ == "__main__":
    main()
