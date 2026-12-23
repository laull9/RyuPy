"""固定 CP3.12 notes 协议；CP3.9 缺 API 单独取证，不把上述能力混为两个版本通过。"""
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
    for name in ("main","errors","inherit","layout","version","control","refuse"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            cp=subprocess.run([sys.executable,"-IBS",src],cwd=root,env=env,capture_output=True)
            assert cp.returncode==0 and not cp.stderr
            (receipt/"cp312.stdout").write_bytes(cp.stdout)
            if name in ("version","control"):
                b=subprocess.run([cp39,"-IBS",src],cwd=root,env=env,capture_output=True)
                assert b.returncode==0 and not b.stderr
                (receipt/"cp39.stdout").write_bytes(b.stdout)
                if name=="control":assert cp.stdout==b.stdout
                else:
                    assert b.stdout.startswith(b"root False\nbound False\nmissing AttributeError "),b.stdout
                    assert cp.stdout.startswith(b"root True\nbound True\nadded "),cp.stdout
                    assert b.stdout.splitlines()[-1]==cp.stdout.splitlines()[-1]
                    print("CP3.9 无 add_note；手写 notes 属性独立存在",flush=True)
            def check(tag,row,streams):
                out,err=streams
                assert row["failure"] is None,(tag,row)
                if old and name!="control":
                    prefix={"main":b"before False\n","version":b"root False\nbound False\nmissing AttributeError 'ValueError' object has no attribute 'add_note'\n"}.get(name,b"")
                    badattr={"layout":"__notes__","version":"__notes__"}.get(name,"add_note")
                    assert row["exit"]==1 and out==prefix and ("has no attribute '"+badattr+"'").encode() in err,(name,tag,out,err)
                elif name=="refuse":
                    assert row["exit"]==1 and not out and b"native exception notes require ordinary attribute layout without custom descriptors" in err,(tag,out,err)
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
            label="保留负边界" if name=="refuse" else "确认旧错" if old and name!="control" else "CP3.12/双 PIC/实际PE/删源OneFile对齐"
            print(name,label,len(cp.stdout),"字节",flush=True)
if __name__=="__main__": main()
