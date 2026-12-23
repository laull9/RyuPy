"""真实普通订阅槽 descriptor 的双 CP、默认 JIT、PE 与删源迁移；既有其它拒绝继续。"""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4]);old=sys.argv[4]=="old"
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    for name in ("main","order","errors","ordered","control","refuse","refuse_getter","iter_guard","private_guard"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and not(a.stderr or b.stderr)
            for tag,obj in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(obj.stdout)
            def check(tag,row,streams):
                out,err=streams
                assert row["failure"] is None,(tag,row)
                if old and name in ("main","order","ordered","refuse","refuse_getter"):
                    failure={"main":b"DerivedSlot","order":b"Slot","ordered":b"Getter","refuse":b"NeedsName","refuse_getter":b"Exotic"}[name]
                    assert row["exit"]==1 and not out and b"'"+failure+b"' object is not callable" in err,(tag,out,err)
                elif old and name=="errors":
                    assert row["exit"]==0 and not err and out!=a.stdout and b"lookup TypeError []" in out,(tag,out,err)
                elif name in ("refuse","refuse_getter"):
                    assert row["exit"]==1 and not out and b"subscription descriptor requires ordinary getter without __set_name__" in err,(tag,out,err)
                elif name=="iter_guard":
                    assert row["exit"]==1 and not out and b"'Table' object is not iterable" in err,(tag,out,err)
                elif name=="private_guard":
                    assert row["exit"]==1 and not out and b"zip_longest: custom descriptor for __getitem__ is not supported" in err,(tag,out,err)
                else: assert (row["exit"],out,err)==(0,a.stdout,b""),(name,tag,row,out,err,a.stdout)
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
            label="保留负控" if name in ("refuse","refuse_getter","iter_guard","private_guard") else "确认旧错" if old and name!="control" else "双 CP/双 PIC/PE/删源 OneFile 对齐"
            print(name,label,len(a.stdout),"字节",flush=True)
if __name__=="__main__": main()
