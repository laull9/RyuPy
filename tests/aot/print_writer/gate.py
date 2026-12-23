"""锁定原软件、双 CP/双 PIC、真实 PE 与删源搬迁的 OneFile；旧错误必须按路径分类。"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def original(root, archive):
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=="aab9e56047c8ac41ed798fa36d892a37aca6b3e9159f3e0c24bc64a9b3ac7b7a"
    with tarfile.open(archive) as f:
        prefix="termcolor-2.4.0/src/termcolor/"
        for member in f.getmembers():
            if not(member.isfile() and member.name.startswith(prefix) and member.name.endswith(".py")): continue
            name=member.name[len(prefix):]
            assert "/" not in name and name not in (".","..")
            dest=root/"termcolor"/name
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(f.extractfile(member).read())

def compare(case, old, row, streams, oracle):
    out,err=streams
    assert row["failure"] is None
    if not old or case in ("ordinary","fixed","disabled","typed"):
        assert (row["exit"],out,err)==(0,oracle,b""),(case,row,out,err,oracle)
        return "对齐"
    if case in ("main","cprint"):
        kind=b"Text" if case=="main" else b"Token"
        assert row["exit"]==1 and not out and b"argument must be 'str', got '"+kind+b"'" in err,(case,row,out,err)
    else:
        assert row["exit"]==0 and not err and out!=oracle,(case,row,out,err)
        witness=(b"lookup True ['bool', 'str', 'lookup']" if case=="failures"
                 else b"['convert', 'first lookup', ('first', False, 'keep')")
        assert witness in out,(case,out,witness)
    return "验证旧错"

def main():
    cli,cp39,proof,archive=map(lambda s:Path(s).resolve(),sys.argv[1:5])
    old=sys.argv[5]=="old"
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    cases = ["main","failures","stdout","ordinary","cprint","fixed"]
    if not old: cases += ["disabled", "typed"]
    for case in cases:
        receipt=proof/case/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py"
            if case in ("cprint","fixed"): original(root,archive)
            fixture=HERE.parents[1]/"projects/entries/termcolor_sample.py" if case=="fixed" else HERE/(case+".py")
            shutil.copyfile(fixture,src)
            cp=[subprocess.run([exe,"-BES",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            a,b=cp
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and not(a.stderr or b.stderr)
            for key,obj in zip(("cp312","cp39"),cp): (receipt/(key+".stdout")).write_bytes(obj.stdout)
            def run(label,cmd,opts):
                return native.run_process(cmd,root,opts,receipt/label,120,receipt,check=False)
            for tag,cmd,opts in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                result=run(tag,cmd,opts)
                compare(case,old,result,native.streams(receipt,tag),a.stdout)
            result=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            pe=root/"PE"/"internal"/"main.dll"
            assert result["failure"] is None and result["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
            if case=="ordinary": shutil.copyfile(pe,proof/"ordinary-pe.dll")
            result=run("pe",[shutil.which("dotnet"),pe],env)
            compare(case,old,result,native.streams(receipt,"pe"),a.stdout)
            build,exe=native.build(cli,src,[],root/"out",receipt,env)
            assert exe is not None,(case,build)
            result,streams=native.relocate(exe,root,receipt)
            verdict=compare(case,old,result,streams,a.stdout)
            print(case,verdict,"双 CP/双 PIC/PE/删源 OneFile",len(a.stdout),"CP 字节",flush=True)
if __name__=="__main__": main()
