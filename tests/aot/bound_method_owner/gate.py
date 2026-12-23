"""固定双 CP；同父树旧特性与新增 owner 元数据独立，真 JIT 和搬迁 OneFile 比对。"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"utf8_buffer"))
import gate as previous
native=previous.gate

def main():
    p=argparse.ArgumentParser()
    for key in ("cli","cp39","archive","evidence"):
        p.add_argument("--"+key, type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--stock",action="store_true")
    o=p.parse_args()
    assert sys.version_info[:3] == (3,12,13)
    assert subprocess.check_output([o.cp39,"-V"]).strip() == b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    for case in (("main","consumer") if o.stock else ("main","consumer","utf8")):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            evidence=o.evidence/case/"evidence"; evidence.mkdir(parents=True)
            source=root/"main.py"
            if case == "consumer":
                previous.extract(o.archive,"25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88",
                                 "sortedcontainers-2.4.0/sortedcontainers/",root/"sortedcontainers")
            shutil.copyfile(HERE.parent/"utf8_buffer_init/main.py" if case == "utf8" else HERE/(case+".py"),source)
            args=["-IBS","-c","import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')",root,source]
            a,b=[subprocess.run([exe,*args],cwd=root,env=env,timeout=50,capture_output=True) for exe in (sys.executable,o.cp39)]
            assert a.returncode == b.returncode == 0 and a.stdout == b.stdout and a.stdout and not (a.stderr or b.stderr)
            (evidence/"cp39.stdout").write_bytes(b.stdout); (evidence/"cp312.stdout").write_bytes(a.stdout)
            for pic in ("0","1"):
                arm="jit"+pic
                row=native.run_process([o.cli,"--native","run",source],root,dict(env,RYUPY_PIC=pic),evidence/arm,120,evidence,check=False)
                out,err=native.streams(evidence,arm)
                assert not row["failure"]
                if o.stock:
                    assert row["exit"] == 1 and out == (b"[1, 2, 3, 4] [4, 3, 2, 1]\n" if case=="consumer" else b"") and b"'function' object has no attribute '__self__'" in err,(case,row,out,err)
                else: assert row["exit"] == 0 and (out,err) == (a.stdout,b""),(case,row,out,err)
            if o.stock:
                print(case,"父提交双 PIC 均未取得 __self__",flush=True)
                continue
            row,binary=native.build(o.cli,source,[],root/"build",evidence,env); assert binary is not None,(case,row)
            row,streams=native.relocate(binary,root,evidence)
            assert not row["failure"] and row["exit"] == 0 and streams == (a.stdout,b""),(case,row,streams)
            print(case,"双 CP、双 PIC、删除源码搬迁 OneFile",len(a.stdout),"字节",flush=True)

if __name__ == "__main__": main()
