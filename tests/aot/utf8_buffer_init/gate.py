"""普通行为双版本比对；显式 object.__new__ 版本差异、未授权协议、真实未改包分开核验。"""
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
    for key in ("cli","cp39","toml","click","evidence"):
        p.add_argument("--"+key, required=True, type=lambda s: Path(s).resolve())
    p.add_argument("--stock", action="store_true")
    o = p.parse_args()
    assert sys.version_info[:3] == (3,12,13)
    assert subprocess.check_output([o.cp39,"-V"]).strip() == b"Python 3.9.25"
    env = {k: os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    for case in (("main",) if o.stock else ("main","exception","version","limits","decoder","consumer","click")):
        evidence = o.evidence / case / "evidence"
        evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entry = root / "main.py"
            if case == "consumer":
                previous.extract(o.toml, "b3bda1d108d5dd99f4a20d24d9c348e91c4db7ab1b749200bded2f839ccbe68f", "toml-0.10.2/toml/", root/"toml")
            if case == "click":
                previous.extract(o.click, "ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de", "click-8.1.7/src/click/", root/"click")
            src = CORE/"main.py" if case == "decoder" else ROOT/"tests/projects/entries/click_sample.py" if case == "click" else HERE/(case+".py")
            shutil.copy2(src,entry)
            args = ["-IBS","-c","import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')",root,entry]
            cp,alt = [subprocess.run([exe,*args],cwd=root,env=env,capture_output=True,timeout=45) for exe in (sys.executable,o.cp39)]
            assert cp.returncode == alt.returncode == 0 and cp.stdout and not (cp.stderr or alt.stderr)
            for name,row in (("cp312",cp),("cp39",alt)): (evidence/(name+".stdout")).write_bytes(row.stdout)
            if case == "version":
                assert cp.stdout == b"True True True\nTrue True\nTrue True\n" and alt.stdout.startswith(b"True False False\n") and alt.stdout.count(b"is not safe") == 2
            else: assert cp.stdout == alt.stdout
            expected = cp.stdout
            if case == "limits":
                assert expected == b"proxy allowed True\n['readable', 'writable', 'seekable']\ndestructor allowed\nallocator allowed\n4 False\n"
                expected = b"proxy refused True\n[]\ndestructor refused\nallocator refused\n4 True\n"
            for pic in ("0","1"):
                arm = "jit"+pic
                row=native.run_process([o.cli,"--native","run",entry],root,dict(env,RYUPY_PIC=pic),evidence/arm,120,evidence,check=False)
                out,err=native.streams(evidence,arm)
                if o.stock: assert row["exit"] == 1 and not out and b"unsupported native UTF-8 subclass member: __init__" in err, (row,out,err)
                elif case == "click": assert row["exit"] == 1 and not out and b"unsupported native UTF-8 subclass member: __del__" in err, (row,out,err)
                else: assert row["exit"] == 0 and (out,err) == (expected,b""), (case,row,out,err,expected)
                assert not row["failure"]
            if o.stock: continue
            row,binary=native.build(o.cli,entry,[],root/"build",evidence,env)
            assert binary is not None, (case,row,native.streams(evidence,"build"))
            row,streams=native.relocate(binary,root,evidence)
            assert not row["failure"]
            if case == "click": assert row["exit"] == 1 and not streams[0] and b"unsupported native UTF-8 subclass member: __del__" in streams[1], (row,streams)
            else: assert row["exit"] == 0 and streams == (expected,b""), (case,row,streams)
            label = "仅 CP3.12 语义" if case == "version" else "保守拒绝" if case in ("limits","click") else "双CP逐字一致"
            print(case, "双PIC与源删除搬迁OneFile",label,flush=True)


if __name__ == "__main__":
    main()
