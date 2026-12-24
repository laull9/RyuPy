"""Exact b079 old comparison, original v21 two linked-source graphs. Never count old refusals CP-compatible."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from fixtures import CASES,HASHES
def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()
def audit(pe,reader,w,name,phase):
    status,out,err=run(["dotnet",reader,pe],w)
    assert status==0 and not err,(name,phase,status,err)
    data=json.loads(out);hits=[];star=[];registers=[]
    for m in data["Methods"]:
        il=m["IL"]
        for i,x in enumerate(il):
            if x["Op"]!="call" or not str(x["Arg"]).startswith("[RyuPy.Runtime]RyuPy.Runtime."):continue
            if "CaptureLinkedNamespaceValue[" in str(x["Arg"]):
                hits.append((m["Name"],x["Offset"],x["Arg"],[(v["Op"],v["Arg"]) for v in il[max(0,i-12):i]]))
            if "ImportAnnotationFlowStar[" in str(x["Arg"]) or "ImportStar[" in str(x["Arg"]):
                star.append((m["Name"],x["Offset"],x["Arg"]))
            if "PyModules::RegisterSourceLocated[" in str(x["Arg"]):
                t=il[i-16:i];registers.append((t[0]["Arg"], t[3]["Arg"],t[8]["Arg"]))
    print("ACTUAL_OLD_PE",name,phase,data["Sha256"],"registered",registers,"capture",hits,"star",star,flush=True)
    return hits,star
def case(cli,cp39,cp312,reader,name,files):
    with tempfile.TemporaryDirectory(prefix="ryu-v21-linked-old-") as td:
        w=Path(td);src=w/"src";src.mkdir()
        for f,s in files.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding="utf-8")
        hashes={f:sha((src/f).read_bytes()) for f in files}
        assert hashes==HASHES[name],(name,hashes)
        entry=src/"entry.py"
        cp=[run([x,"-BS",entry],w) for x in (cp39,cp312)]
        wanted=b"root ['old'] ['old']\n" if name=="linked_value_control" else b"root ['old'] 11\n"
        assert cp==[(0,wanted,b"")]*2,(name,cp)
        print("CP_RAW",name,cp[0],hashes,flush=True)
        native=run([cli,"--native","run",entry],w)
        print("OLD_JIT",name,native,"matches_cp",native==cp[0],flush=True)
        out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w)
        print("OLD_BUILD",name,built[0],built[2].decode(errors="replace"),flush=True)
        jitpe=src/"__pycache__/entry/internal/entry.dll";jit_hits=[];jit_star=[]
        if jitpe.is_file():jit_hits,jit_star=audit(jitpe,reader,w,name,"JIT")
        if built[0]!=0:
            pes=list(out.rglob("entry.dll"));ilcs=list(out.rglob("*.ilc.rsp"))
            print("OLD_BUILD_NO_SUCCESS",name,"PE",pes,"ILC",ilcs,flush=True)
            if name=="linked_value_guard" and native[0]!=0 and b"E0100" in native[2] and b"E0100" in built[2] and not jitpe.is_file() and not pes and not ilcs:
                print("OLD_LINKED_GUARD_STATIC_BOTH_NOT_CP",name,flush=True);return
            raise AssertionError(("unexpected old build outcome",name,native,built))
        assert list(out.rglob("*.ilc.rsp")),built
        pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
        ilc_hits,ilc_star=audit(pe,reader,w,name,"ILC")
        assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
        folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
        moved=run([exe],empty,env)
        print("OLD_MOVED",name,moved,"matches_cp",moved==cp[0],sha(exe.read_bytes()),flush=True)
        trace=[v.read_bytes().lower() for v in w.glob("trace.*")]
        assert sum(b"transferring control:" in v for v in trace)>=2 and not any(k in t for t in trace for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
        assert name=="linked_value_control",(name,moved,native)
        # Exact observed v21 outcome, not a permissive relabel: equality proves the AOT refusal predates v21.
        expected=(1,b"",b"NotImplementedError: linked class source binding requires a plain native value in the current class body\n")
        assert native==cp[0] and moved==expected and not jit_hits and not jit_star and not ilc_star,(name,native,moved,jit_hits,ilc_star)
        assert len(ilc_hits)==1 and ("ldstr","key") in ilc_hits[0][3] and any(op=="ldstr" and str(arg)=="@linked:@live:use#Pair,shapes#Root,shapes#Peer" for op,arg in ilc_hits[0][3]),ilc_hits
        print("OLD_CONTROL_SAME_REAL_AOT_NI_NOT_CP",name,flush=True)
def main():
    cli,cp39,cp312,reader=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    failed=[]
    for name,files in CASES.items():
        try:case(cli,cp39,cp312,reader,name,files)
        except Exception:traceback.print_exc();failed.append(name)
    print("OLD_LINKED_COMPARISON_FAILURES",failed,flush=True);assert not failed
if __name__=="__main__":main()
