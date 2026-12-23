"""对照精确 main 与默认候选；不以编译开关选择方法元数据，不把托管 PE 当成 NativeAOT。"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def package(archive, root):
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=="25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88"
    prefix="sortedcontainers-2.4.0/sortedcontainers/"
    with tarfile.open(archive) as src:
        for m in src:
            if not m.isfile() or not m.name.startswith(prefix): continue
            rel=Path(m.name.removeprefix(prefix)); assert not rel.is_absolute() and ".." not in rel.parts
            dest=root/"sortedcontainers"/rel; dest.parent.mkdir(parents=True,exist_ok=True)
            with src.extractfile(m) as stream,dest.open("wb") as f: shutil.copyfileobj(stream,f)

def main():
    p=argparse.ArgumentParser()
    for key in ("cli","cp39","archive","evidence"):
        p.add_argument("--"+key,type=lambda s:Path(s).resolve(),required=True)
    p.add_argument("--stock",action="store_true")
    o=p.parse_args()
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([o.cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    for case in (("main","consumer") if o.stock else ("main","consumer","negative")):
        proof=o.evidence/case/"evidence"; proof.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/"main.py"; shutil.copyfile(HERE/(case+".py"),source)
            if case=="consumer": package(o.archive,root)
            args=["-IBS","-c","import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')",root,source]
            a,b=[subprocess.run([exe,*args],cwd=root,env=env,capture_output=True,timeout=60) for exe in (sys.executable,o.cp39)]
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and a.stdout and not (a.stderr or b.stderr)
            (proof/"cp39.stdout").write_bytes(b.stdout); (proof/"cp312.stdout").write_bytes(a.stdout)
            def check(arm,row):
                out,err=native.streams(proof,arm)
                assert not row["failure"]
                if o.stock:
                    assert row["exit"]==1 and out==(b"[1, 2, 3, 4] [4, 3, 2, 1]\n" if case=="consumer" else b"") and b"'function' object has no attribute '__self__'" in err,(case,arm,row,out,err)
                else: assert row["exit"]==0 and (out,err)==(a.stdout,b""),(case,arm,row,out,err)
            for arm,cmd,settings in (("cli",[o.cli,"run",source],env),
                ("pic0",[o.cli,"--native","run",source],dict(env,RYUPY_PIC="0")),
                ("pic1",[o.cli,"--native","run",source],dict(env,RYUPY_PIC="1"))):
                check(arm,native.run_process(cmd,root,settings,proof/arm,120,proof,check=False))
            # 独立编译并直接交 dotnet 执行真正的应用 PE，而不复用 run 的进程或输出。
            result=native.run_process([o.cli,"--native","build",source,"-o",root/"PE"],root,env,proof/"pemade",120,proof,check=False)
            assert result["exit"]==0 and not result["failure"],(case,result,native.streams(proof,"pemade"))
            pe=root/"PE"/"internal"/"main.dll"
            assert pe.read_bytes()[:2]==b"MZ" and not list(pe.parent.glob("*CPython*"))
            if case=="main":
                deps=o.evidence/"assembly"; deps.mkdir()
                for dep in pe.parent.glob("*.dll"):
                    if dep != pe: shutil.copy2(dep,deps/dep.name)
            check("pe",native.run_process([shutil.which("dotnet"),pe],proof,env,proof/"pe",90,proof,check=False))
            if o.stock:
                print(case,"main CLI/双 PIC/实际应用 PE 均复现旧错误",flush=True)
                continue
            result,one=native.build(o.cli,source,[],root/"build",proof,env); assert one is not None,(case,result)
            row,streams=native.relocate(one,root,proof)
            assert not row["failure"] and row["exit"]==0 and streams==(a.stdout,b""),(case,row,streams)
            print(case,"默认构建双 CP/CLI/双 PIC/PE/删源搬迁 OneFile",len(a.stdout),"字节",flush=True)
if __name__=="__main__": main()
