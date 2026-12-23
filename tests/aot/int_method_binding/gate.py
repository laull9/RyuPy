"""原生 int 的既有开关为显式合同；默认失败和旧显式方法非对象身份均保留。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def main():
    cli,cp39,proof=map(lambda s:Path(s).resolve(),sys.argv[1:4])
    arm=sys.argv[4]; assert arm in ("default","old","new")
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    for case in ("main","alias","control","refuse"):
        receipt=proof/case/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(case+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and not(a.stderr or b.stderr)
            for tag,obj in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(obj.stdout)
            reject=case=="refuse" or (arm=="default" and case!="control")
            missing=arm=="old" and case in ("main","alias")
            def check(label,row,streams):
                out,err=streams
                assert not row["failure"],(label,row,err)
                if reject:
                    assert row["exit"]==1 and not out and err.startswith(b"[E0100] Error:"),(case,label,row,out,err)
                elif missing:
                    assert row["exit"]==1 and not out and b"__self__" in err,(case,label,row,out,err)
                else:
                    assert (row["exit"],out,err)==(0,a.stdout,b""),(case,label,row,out,err,a.stdout)
            def run(tag,cmd,e):
                return native.run_process(cmd,root,e,receipt/tag,120,receipt,check=False)
            for tag,cmd,e in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                row=run(tag,cmd,e);check(tag,row,native.streams(receipt,tag))
            row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            pe=root/"PE"/"internal"/"main.dll"
            if reject:
                check("PE-build",row,native.streams(receipt,"pemade"))
                assert not pe.exists()
            else:
                assert not row["failure"] and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
                row=run("pe",[shutil.which("dotnet"),pe],env);check("PE",row,native.streams(receipt,"pe"))
            build,exe=native.build(cli,src,[],root/"out",receipt,env)
            if reject:
                assert exe is None and build["status"]=="unsupported",(case,build)
            else:
                assert exe is not None,(case,build)
                row,streams=native.relocate(exe,root,receipt);check("OneFile",row,streams)
            print(arm,case,"原布局拒绝" if reject else "旧方法元数据红" if missing else "双 CP/PIC/PE/删源 OneFile 对齐",len(a.stdout),"字节",flush=True)
if __name__=="__main__": main()
