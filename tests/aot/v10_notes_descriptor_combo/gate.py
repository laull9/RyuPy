"""v10 cross-component actual notes+context/next/subscript contract, version-specific CP reference."""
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
    for name in ("main","guard"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr)
            for tag,obj in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(obj.stdout)
            assert a.stdout.startswith(b"notes-api True\n") and b.stdout.startswith(b"notes-api False\n")
            if name=="main":
                # 3.9 absent API: only actual descriptor events, chains and ordinary consumer control are cross-version equal.
                prefixes=(b"cursor-events ",b"table-events ",b"normal-events ",b"chain ",b"escaped ",b"normal ")
                assert [x for x in a.stdout.splitlines() if x.startswith(prefixes)]==[x for x in b.stdout.splitlines() if x.startswith(prefixes)]
                assert b.stdout.count(b"no-api False\n")==2 and a.stdout.count(b"shared True True")==2
            else:
                assert b"effects ['named', 'getter', ('read', 3)] True" in a.stdout
                assert b"effects ['named', 'getter', ('read', 3)] False" in b.stdout
            def check(tag,row,streams):
                out,err=streams
                assert row["failure"] is None,(tag,row)
                if name=="guard":
                    assert row["exit"]==0 and not err and out.startswith(b"notes-api True\nguard ")
                    assert b"subscription descriptor requires ordinary getter without __set_name__" in out
                    assert out.endswith(b"effects [] False\n"),(tag,out,err)
                else:
                    assert (row["exit"],out,err)==(0,a.stdout,b""),(name,tag,row,out,err,a.stdout)
            def run(tag,cmd,e):return native.run_process(cmd,root,e,receipt/tag,120,receipt,check=False)
            for tag,cmd,e in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                row=run(tag,cmd,e);check(tag,row,native.streams(receipt,tag))
            row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            pe=root/"PE"/"internal"/"main.dll"
            assert row["failure"] is None and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
            row=run("pe",[shutil.which("dotnet"),pe],env);check("PE",row,native.streams(receipt,"pe"))
            build,exe=native.build(cli,src,[],root/"out",receipt,env)
            assert exe is not None,(name,build)
            row,streams=native.relocate(exe,root,receipt);check("OneFile",row,streams)
            label="CP3.12组合等值；3.9无API、其余描述符事件一致" if name=="main" else "旧__set_name__拒绝且无任意getter/notes副作用"
            print(name,label,len(a.stdout),len(b.stdout),"bytes, actual PE/native source-free OneFile",flush=True)
if __name__=="__main__":main()
