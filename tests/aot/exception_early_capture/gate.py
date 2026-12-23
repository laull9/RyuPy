"""真实 native exception receiver 的显式早捕获；默认仍旧，CP3.12 notes 单列。"""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4]);mode=sys.argv[4];early=mode=="early"
    assert mode in ("old","default","early")
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    for name in ("main","shapes","star","context","notes","control","property_guard"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            cp=subprocess.run([sys.executable,"-IBS",src],cwd=root,env=env,capture_output=True)
            assert cp.returncode==0 and not cp.stderr
            (receipt/"cp312.stdout").write_bytes(cp.stdout)
            if name!="notes":
                b=subprocess.run([cp39,"-IBS",src],cwd=root,env=env,capture_output=True)
                assert b.returncode==0 and not b.stderr and b.stdout==cp.stdout
                (receipt/"cp39.stdout").write_bytes(b.stdout)
            def check(tag,row,streams):
                out,err=streams
                assert row["failure"] is None,(tag,row)
                if name=="property_guard":
                    # 已知异常 getter 未执行的旧语义差异；不把它算作成功，也不在此扩大 descriptor。
                    assert cp.stdout==b"LookupError ['getter']\n"
                    assert (row["exit"],out,err)==(0,b"TypeError ['arg']\n",b""),(name,tag,row,out,err)
                elif not early and name=="notes":
                    assert row["exit"]==1 and not out and b"has no attribute '__notes__'" in err,(tag,out,err)
                elif not early and name!="control":
                    old_mark={"main":b"RuntimeError ['unexpected']","shapes":b"next next ['action arg'","star":b"AttributeError ['items', 'options']","context":b"lookup False True ['arg']"}[name]
                    assert row["exit"]==0 and not err and out!=cp.stdout and old_mark in out,(name,tag,out,err)
                else: assert (row["exit"],out,err)==(0,cp.stdout,b""),(name,tag,row,out,err,cp.stdout)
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
            label="旧getter域外" if name=="property_guard" else "CP3.12/双PIC/PE/删源OneFile对齐" if early or name=="control" else "默认仍旧错"
            print(mode,name,label,len(cp.stdout),"字节",flush=True)
if __name__=="__main__": main()
