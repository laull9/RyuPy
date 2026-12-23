"""仅诊断真实原生frame边界：固定双CP，旧默认/显式native CLI、真实PE和删源搬迁OneFile。无产品变化。"""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native
def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4])
    assert sys.version_info[:3]==(3,12,13)
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
    for name in ("ordinary","arguments","generators","trace_identity","traceback_only","audit","control"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr),(name,a,b)
            for tag,c in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(c.stdout)
            print("CP_ORACLE",name,"equal",a.stdout==b.stdout,"cp39",repr(b.stdout),"cp312",repr(a.stdout),flush=True)
            def run(tag,cmd,e):return native.run_process(cmd,root,e,receipt/tag,120,receipt,check=False)
            def check(tag,row,streams):
                out,err=streams
                assert row["failure"] is None and row["exit"]==0 and not err,(name,tag,row,out,err)
                print("NATIVE_OLD",name,tag,repr(out),flush=True)
                if name=="control":
                    assert out==a.stdout==b.stdout,(name,tag,out,a.stdout,b.stdout)
                elif name=="traceback_only":
                    assert out.splitlines()[0]==a.stdout.splitlines()[0]==b.stdout.splitlines()[0],(name,tag,out,a.stdout,b.stdout)
                    for key in (b"f_back",b"f_lasti",b"f_locals",b"f_globals",b"f_builtins",b"f_trace"):
                        assert b"native frame field "+key+b" is not supported" in out,(name,tag,key,out)
                    assert b"native code field co_code is not supported" in out,(name,tag,out)
                else:
                    assert out!=a.stdout and out!=b.stdout,(name,tag,out,a.stdout,b.stdout)
                    assert b"AttributeError" in out and b"module 'sys' has no attribute " in out,(name,tag,out)
                    if name!="audit": assert b"'_getframe'" in out,(name,tag,out)
            for tag,cmd,e in [("default",[cli,"run",src],env),("native",[cli,"--native","run",src],env)]:
                row=run(tag,cmd,e);check(tag,row,native.streams(receipt,tag))
            row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            pe=root/"PE"/"internal"/"main.dll"
            assert row["failure"] is None and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
            row=run("pe",[shutil.which("dotnet"),pe],env);check("pe",row,native.streams(receipt,"pe"))
            build,exe=native.build(cli,src,[],root/"out",receipt,env)
            assert exe is not None,(name,build)
            row,streams=native.relocate(exe,root,receipt);check("OneFile",row,streams)
    print("FRAME_DIAGNOSIS_ONLY_NO_CODE_CHANGE",flush=True)
if __name__=="__main__":main()
