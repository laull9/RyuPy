"""固定原类作用域genexpr对照：真实双CP、旧默认JIT/PE/OneFile，不能用未运行作为支持。"""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native
def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4])
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    for name in ("lazy","eager","failed","exception","control","list_guard","multi_guard","derived_guard","decorated_guard","lexical_guard","nested_scope_guard"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);shutil.copytree(HERE/name,root,dirs_exist_ok=True);src=root/"main.py"
            a,b=[subprocess.run([exe,"-BS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr) and a.stdout==b.stdout,(name,a,b)
            for tag,obj in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(obj.stdout)
            def run(tag,cmd,e):return native.run_process(cmd,root,e,receipt/tag,120,receipt,check=False)
            def check(tag,row):
                out,err=native.streams(receipt,tag)
                assert row["failure"] is None,(name,tag,row)
                if name=="control": assert (row["exit"],out,err)==(0,a.stdout,b""),(name,tag,row,out,err)
                else:
                    assert row["exit"]==1 and not out and b"[E0100]" in err,(name,tag,row,out,err)
                    if name in ("lazy","eager","failed","exception"):
                        assert "类体推导式的作用域尚未接入".encode() in err,(name,tag,err)
            for tag,cmd,e in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                check(tag,run(tag,cmd,e))
            row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            if name!="control":
                check("pemade",row)
                build,exe=native.build(cli,src,[],root/"out",receipt,env)
                assert exe is None and build["status"]=="unsupported",(name,build)
            else:
                pe=root/"PE"/"internal"/"main.dll"
                assert row["failure"] is None and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
                check("pe",run("pe",[shutil.which("dotnet"),pe],env))
                build,exe=native.build(cli,src,[],root/"out",receipt,env)
                assert exe is not None,(name,build)
                row,streams=native.relocate(exe,root,receipt)
                assert row["failure"] is None and (row["exit"],*streams)==(0,a.stdout,b""),(name,row,streams)
            print(name,"双CP/真实旧E0100" if name!="control" else "双CP/真实旧JIT/物理PE/删源OneFile",len(a.stdout),"字节",flush=True)
if __name__=="__main__": main()
