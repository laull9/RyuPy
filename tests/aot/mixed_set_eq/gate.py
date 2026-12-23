"""独立mixed集合相等安全键与缓存守卫的双CP、真实新JIT/PE/OneFile。"""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native
def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4]);assert sys.version_info[:3]==(3,12,13)
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
    for name in ("mixed","mixed_nested","mixed_values","mixed_user","control"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr),(name,a,b)
            assert a.stdout==b.stdout,(name,a.stdout,b.stdout)
            for tag,obj in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(obj.stdout)
            if name=="mixed_user": print("CP39_MIXED_USER",repr(b.stdout),"CP312_MIXED_USER",repr(a.stdout),flush=True);assert b"hash" not in a.stdout
            def run(tag,cmd,e):return native.run_process(cmd,root,e,receipt/tag,120,receipt,check=False)
            def check(tag,row,streams):
                out,err=streams
                assert row["failure"] is None and row["exit"]==0 and not err,(name,tag,row,out,err)
                if name!="mixed_user":
                    assert out==a.stdout,(name,tag,out,a.stdout)
                else:
                    guarded={b"set frozen eq",b"frozen set eq",b"set frozen ne",b"frozen set ne",b"exact left",b"exact right",b"nested user"}
                    rows=out.splitlines();cp_rows=a.stdout.splitlines();assert len(rows)==len(cp_rows)==11,(tag,out,a.stdout)
                    for got,expected in zip(rows,cp_rows):
                        label=next((k for k in guarded if got.startswith(k+b" ")),None)
                        if label is not None:
                            assert expected.startswith(label+b" ") and got==label+b" NotImplementedError []",(tag,got,expected)
                        else:
                            assert got==expected,(tag,got,expected)
            for tag,cmd,e in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                row=run(tag,cmd,e);check(tag,row,native.streams(receipt,tag))
            row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            pe=root/"PE"/"internal"/"main.dll"
            assert row["failure"] is None and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
            row=run("pe",[shutil.which("dotnet"),pe],env);check("pe",row,native.streams(receipt,"pe"))
            build,exe=native.build(cli,src,[],root/"out",receipt,env)
            assert exe is not None,(name,build)
            row,streams=native.relocate(exe,root,receipt);check("OneFile",row,streams)
            print(name,"真实新双CP/JIT/PE/删源OneFile（用户键guard单独）",len(a.stdout),"字节",flush=True)
if __name__=="__main__":main()
