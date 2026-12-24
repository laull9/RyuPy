"""Existing external ordinary module attribute deletion boundary, no star on either arm."""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
FILES={"leaf.py":"alpha=1\nbeta=2\ndel alpha\nalpha=3\n","entry.py":"import leaf\ndel leaf.alpha\nprint(leaf.beta,hasattr(leaf,'alpha'))\n"}
CP=(0,b"2 False\n",b"")
EXPECTED=(1,b"",b'Traceback (most recent call last):\n  File "entry.py", line 2, in <module>\nNotImplementedError: module attribute deletion requires global-slot synchronization\n')
def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()
def audit(pe,reader,w,phase):
    d=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)],cwd=w))
    hits=[];star=[]
    for m in d["Methods"]:
        il=m["IL"]
        for i,x in enumerate(il):
            if x["Op"]!="call":continue
            arg=str(x["Arg"])
            if ("FlowStar[" in arg or "ImportStar[" in arg):star.append((m["Name"],arg))
            if arg.startswith("[RyuPy.Runtime]RyuPy.Runtime.") and ("DelAttr[" in arg or "DeleteAttr[" in arg):
                hits.append((m["Name"],x["Offset"],arg,[(q["Op"],q["Arg"]) for q in il[max(0,i-10):i]]))
    assert not star and len(hits)==1 and any(k=="ldstr" and v=="alpha" for k,v in hits[0][-1]),(phase,hits,star)
    print("ACTUAL_EXTERNAL_NO_STAR_DELETE_PE",phase,d["Sha256"],hits,flush=True)
def main():
    cli,cp39,cp312,reader=map(lambda p:Path(p).resolve(),sys.argv[1:])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    with tempfile.TemporaryDirectory(prefix="ryu-external-delete-old-") as temp:
        w=Path(temp);src=w/"src";src.mkdir()
        for f,s in FILES.items():(src/f).write_text(s)
        entry=src/"entry.py";cp=[run([x,"-BS",entry],w) for x in (cp39,cp312)]
        print("CP_RAW",cp,{f:sha((src/f).read_bytes()) for f in FILES},flush=True);assert cp==[CP,CP]
        native=run([cli,"--native","run",entry],w);print("JIT_RAW",native,flush=True)
        out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w);print("BUILD_RAW",built,flush=True)
        assert built[0]==0 and list(out.rglob("*.ilc.rsp")),built
        pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
        errs=[]
        import traceback
        for phase,p in (("JIT",src/"__pycache__/entry/internal/entry.dll"),("ILC",pe)):
            try:audit(p,reader,w,phase)
            except Exception:traceback.print_exc();errs.append(phase)
        assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
        folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
        moved=run([exe],empty,env);print("MOVED_RAW",moved,sha(exe.read_bytes()),flush=True)
        traces=[v.read_bytes().lower() for v in w.glob("trace.*")]
        assert sum(b"transferring control:" in v for v in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
        assert native==moved==EXPECTED and not errs,(native,moved,errs)
        print("EXISTING_EXTERNAL_DELETE_NOT_CP",flush=True)
if __name__=="__main__":main()
