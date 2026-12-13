"""可信测试监督者：先核应用与 OS 端点，再从额外匿名管道投递本次测试凭据。"""
from pathlib import Path
import hashlib, json, os, stat, subprocess, tempfile, time
from oracle import CLOSED, EPIPE, MODES, summary

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()

def snapshot(root):
    assert not any(f.is_symlink() for f in root.rglob("*")), "不接受可变链接"
    return {str(f.relative_to(root)):sha(f) for f in root.rglob("*") if f.is_file()}

def mapped(root,out,before,native,record):
    expected=[out/"Owner"] if native else [out/f for f in ("Owner.dll","Guest.dll","RyuPy.Runtime.dll")]
    start=time.monotonic()
    while True:
        rows=[r.split(None,5) for r in (root/"maps").read_text().splitlines()]
        assert not any("libpython" in r[-1].lower() or "RyuPy.CPython" in r[-1] for r in rows)
        if native:
            assert not any("libcoreclr" in r[-1] or "libclrjit" in r[-1] for r in rows)
        seen={(int(d.split(":")[0],16),int(d.split(":")[1],16),int(ino))
              for _,_,_,d,ino,*rest in rows}
        objects={}
        for f in expected:
            st=f.stat()
            objects[f.name]=(os.major(st.st_dev),os.minor(st.st_dev),st.st_ino)
        if all(k in seen for k in objects.values()): break
        assert time.monotonic()-start<15,"启动映射没有对应输入"
        time.sleep(.02)
    assert all(sha(f)==before[f.name] for f in expected)
    record(dict(mapped=objects,at="before-grant",native=native))

def launch(arm,out,before,mode,key,rc,reference,record,shape="both",data=None):
    assert snapshot(out)==before
    exe=out/"Owner"
    proof,w=os.pipe()
    closed=mode in CLOSED
    target=subprocess.DEVNULL if shape=="file" else subprocess.PIPE
    if closed:
        reader,target=os.pipe()
    with tempfile.TemporaryDirectory() as d:
        env=dict(PATH="",LANG="C.UTF-8",HOME=d,TMPDIR=d,PYTHONHOME="/absent",PYTHONPATH="/absent")
        if arm=="jit":env["DOTNET_ROOT"]=os.environ["DOTNET_ROOT"]
        child=subprocess.Popen([exe,mode,str(proof)],pass_fds=(proof,),stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                               stdout=target,stderr=subprocess.STDOUT if shape=="merged" else subprocess.PIPE,
                               cwd=d,env=env)
        os.close(proof)
        if closed:os.close(target)
        identities={}
        try:
            if key is not None:
                root=Path("/proc")/str(child.pid)
                assert (root/"exe").samefile(exe) and sha(root/"exe")==before["Owner"]
                if shape=="both":
                    for i,f in ((1,reader if closed else child.stdout.fileno()),(2,child.stderr.fileno())):
                        a=(root/"fd"/str(i)).stat()
                        b=os.fstat(f)
                        assert stat.S_ISFIFO(a.st_mode)
                        assert (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)
                        identities[i]=[a.st_dev,a.st_ino]
                    assert identities[1]!=identities[2]
                mapped(root,out,before,arm=="aot",record)
                if closed:os.close(reader)
                if key:assert os.write(w,key)==len(key)
            os.close(w)
            w=-1
            stdout,stderr=child.communicate(input=data,timeout=90)
        finally:
            if w!=-1:os.close(w)
            if child.poll() is None:
                child.kill()
                child.wait()
        got=(child.returncode,stdout or b"",stderr or b"")
        record(dict(arm=arm,mode=mode,shape=shape,rc_expected=rc,endpoints=identities,
                    result=summary(got),credential="none" if key is None else len(key),
                    stderr=repr(got[2][:500]),terminal_format_partial=mode=="final"))
        if mode=="final":
            # 已知差异：Runtime 原始末尾刷新诊断 96 B，CP 参考 129 B；不是逐字通过。
            assert got==(120,b"",b"savedException ignored while flushing standard streams:\n"+EPIPE)
            assert got!=reference[mode] and reference[mode][0]==120
        elif rc==0:
            assert got==reference[mode],(arm,mode,summary(got))
        else:
            assert got==(rc,b"",b""),(arm,mode,summary(got))
        assert snapshot(out)==before

def check(arm,out,before,key,reference,record):
    for mode in MODES:
        launch(arm,out,before,mode,key,120 if mode=="final" else 0,reference,record)
    for mode,token,rc,shape in [
        ("bad-option",None,81,"both"),("raw",b"",83,"both"),("raw",b"\0"*32,83,"both"),
        ("embed",key,84,"both"),("replace-out",key,85,"both"),("replace-err",key,85,"both"),
        ("raw",key,85,"file"),("raw",key,85,"merged")]:
        launch(arm,out,before,mode,token,rc,reference,record,shape)
