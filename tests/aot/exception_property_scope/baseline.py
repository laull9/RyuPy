"""真实旧native exception property读写删除：不将旧缺口或保留的特殊元数据守卫记为CP支持。"""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native
def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4]);assert sys.version_info[:3]==(3,12,13)
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    for name in ("main","rebind","errors","guard","missing","native_guard","notes_guard","traceback_guard","control"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr) and a.stdout==b.stdout,(name,a,b)
            for tag,obj in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(obj.stdout)
            def run(tag,cmd,e):return native.run_process(cmd,root,e,receipt/tag,120,receipt,check=False)
            def check(tag,row,streams):
                out,err=streams
                assert row["failure"] is None,(name,tag,row)
                if name=="control": assert (row["exit"],out,err)==(0,a.stdout,b""),(name,tag,row,out,err)
                elif name in ("main","rebind"):
                    assert row["exit"]==1 and out!=a.stdout and b"<property object>" in out and b"NotImplementedError: this property deleter shape is not supported" in err,(name,tag,row,out,err)
                elif name in ("errors","missing"):
                    assert row["exit"]==1 and not out and b"NotImplementedError: this property deleter shape is not supported" in err,(name,tag,row,out,err)
                elif name in ("guard","native_guard"):
                    assert (row["exit"],out,err)==(0,b"<property object>\n",b""),(name,tag,row,out,err)
                else:
                    mark={"notes_guard":b"native exception notes require ordinary attribute layout without custom descriptors","traceback_guard":b"native exception traceback overrides are not supported"}[name]
                    assert row["exit"]==1 and not out and mark in err,(name,tag,row,out,err)
            for tag,cmd,e in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                row=run(tag,cmd,e);check(tag,row,native.streams(receipt,tag))
            row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            pe=root/"PE"/"internal"/"main.dll"
            assert row["failure"] is None and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
            row=run("pe",[shutil.which("dotnet"),pe],env);check("pe",row,native.streams(receipt,"pe"))
            build,exe=native.build(cli,src,[],root/"out",receipt,env)
            assert exe is not None,(name,build)
            row,streams=native.relocate(exe,root,receipt);check("OneFile",row,streams)
            print(name,"实际旧语义差异/拒绝" if name!="control" else "双CP/真实JIT/PE/删源OneFile",len(a.stdout),"字节",flush=True)
if __name__=="__main__": main()
