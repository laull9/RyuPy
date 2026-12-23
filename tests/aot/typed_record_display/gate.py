"""真实源文件、双 CP、两种 PIC 与删源搬迁。旧错误是类定义时异常，不是成功运行。"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def main():
    cli, cp39, proof=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    stock=sys.argv[4]=="old"
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    cases = ["main", "errors", "control"]
    if not stock: cases += ["recursive", "history"]
    for case in cases:
        receipt=proof/case/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/"main.py";fixture = (HERE.parents[1]/"validation/namedtuple_display/display.py" if case == "history" else HERE/(case+".py"))
            shutil.copyfile(fixture,src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and not(a.stderr or b.stderr)
            for key,obj in (("cp312",a),("cp39",b)): (receipt/(key+".stdout")).write_bytes(obj.stdout)
            red=stock and case in ("main","errors")
            def check(label,row,streams):
                out,err=streams
                assert not row["failure"],(label,row,err)
                if red:
                    assert row["exit"]!=0 and not out and b"NamedTuple class slot __repr__ is not supported" in err,(label,row,out,err)
                else:
                    assert (row["exit"],out,err)==(0,a.stdout,b""),(label,row,out,err,a.stdout)
            for tag,cmd,opts in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                row=native.run_process(cmd,root,opts,receipt/tag,120,receipt,check=False)
                check(tag,row,native.streams(receipt,tag))
            row=native.run_process([cli,"--native","build",src,"-o",root/"PE"],root,env,receipt/"pemade",120,receipt,check=False)
            pe=root/"PE"/"internal"/"main.dll"
            assert not row["failure"] and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
            row=native.run_process([shutil.which("dotnet"),pe],root,env,receipt/"pe",120,receipt,check=False)
            check("PE",row,native.streams(receipt,"pe"))
            build,exe=native.build(cli,src,[],root/"out",receipt,env)
            assert exe is not None,(case,build)
            row,streams=native.relocate(exe,root,receipt);check("OneFile",row,streams)
            print(case,"验证定义期旧拒绝" if red else "双 CP/双 PIC/PE/迁移 OneFile 对齐",len(a.stdout),"CP 字节",flush=True)
if __name__=="__main__": main()
