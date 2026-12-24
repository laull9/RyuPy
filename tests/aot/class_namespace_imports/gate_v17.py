"""实际CP3.9/3.12、默认native JIT、PE、搬迁单文件；旧编译拒绝保留真实诊断。"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import run_projects_onefile as native

def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4])
    mode=sys.argv[4]; assert mode in ("old","new")
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    positive=("ordinary","ordinary_math","package","failure","publication")
    guards=("from_guard","derived_guard","decorated_guard")
    for name in ("package","from_guard","derived_guard","decorated_guard"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);shutil.copytree(HERE/name,root,dirs_exist_ok=True);src=root/"main.py"
            a,b=[subprocess.run([exe,"-BS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr) and a.stdout==b.stdout,(name,a,b)
            for tag,obj in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(obj.stdout)
            rejected=name in guards or mode=="old" and name in positive
            unregistered=name=="control" or name=="ordinary" and mode=="new"
            def run(tag,cmd,e):return native.run_process(cmd,root,e,receipt/tag,120,receipt,check=False)
            def check(tag,row):
                out,err=native.streams(receipt,tag)
                assert row["failure"] is None,(name,tag,row)
                if rejected:
                    assert row["exit"]==1 and not out and "类体内暂不支持该语句".encode() in err and b"[E0100]" in err,(name,tag,row,out,err)
                elif unregistered:
                    assert row["exit"]==1 and not out and b"ModuleNotFoundError: No module named 'abc'" in err,(name,tag,row,out,err)
                else:
                    assert (row["exit"],out,err)==(0,a.stdout,b""),(name,tag,row,out,err,a.stdout)
            for tag,cmd,e in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                check(tag,run(tag,cmd,e))
            row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            if rejected:
                check("pemade",row)
                build,exe=native.build(cli,src,[],root/"out",receipt,env)
                assert exe is None and build["status"]=="unsupported" and "类体内暂不支持该语句" in build["detail"],(name,build)
            else:
                pe=root/"PE"/"internal"/"main.dll"
                assert row["failure"] is None and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ",(name,row,native.streams(receipt,"pemade"))
                check("pe",run("pe",[shutil.which("dotnet"),pe],env))
                build,exe=native.build(cli,src,[],root/"out",receipt,env)
                assert exe is not None,(name,build)
                row,streams=native.relocate(exe,root,receipt)
                assert row["failure"] is None,(name,row,streams)
                if unregistered:
                    assert row["exit"]==1 and not streams[0] and b"ModuleNotFoundError: No module named 'abc'" in streams[1],(name,row,streams)
                else:
                    assert (row["exit"],*streams)==(0,a.stdout,b""),(name,row,streams)
            print(mode,name,"实际E0100" if rejected else "未注册abc真实拒绝" if unregistered else "双CP/JIT双PIC/实际PE/删源OneFile",len(a.stdout),"字节",flush=True)
if __name__=="__main__": main()
