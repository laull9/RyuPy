"""Same ordinary no-conflict dotted sys.modules assignment on old/new exact products; this is not a new site guard."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
FILES={
  "p/__init__.py": "from .initial import value as renamed\nimport sys,other\nsys.modules['p.leaf']=other\nfrom .leaf import *\n",
  "p/initial.py": "value=4\n",
  "p/leaf.py": "key=11\nabsent:int\n",
  "other.py": "key=19\n",
  "entry.py": "import p,sys,other\nprint(p.key,sys.modules['p.leaf'] is other,hasattr(p,'leaf'))\n"
}
EXPECTED=(1,b"",b'Traceback (most recent call last):\n  File "entry.py", line 1, in <module>\n  File "__init__.py", line 3, in <module>\nNotImplementedError: sys.modules aliases: only new nonempty undotted exact str keys are supported\n')
CP=(0,b"19 True False\n",b"")
def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()
def audit(pe,star_reader,reader,w,phase):
    status,out,err=run(["dotnet",star_reader,pe],w);assert status==0 and not err,(phase,status,err)
    rows=[line.split() for line in out.decode().splitlines()]
    assert [tuple(r[1:5]) for r in rows if r[0]=="IMPORT"]==[("annotation","p","p.leaf","key")],rows
    assert [tuple(r[1:3]) for r in rows if r[0]=="OPEN"]==[("annotation","p.leaf")],rows
    status,out,err=run(["dotnet",reader,pe],w);assert status==0 and not err,(phase,status,err)
    data=json.loads(out);sites=[];mutations=[]
    for m in data["Methods"]:
        il=m["IL"]
        for i,x in enumerate(il):
            if x["Op"]!="call":continue
            arg=str(x["Arg"])
            assert "SealPackageFlowSite[" not in arg and "ImportPackageFlowStar[" not in arg,(phase,m["Name"],x)
            if "PyModules::ImportAnnotationFlowStar[" in arg:sites.append((m["Name"],x["Offset"]))
            if arg.startswith("[RyuPy.Runtime]RyuPy.Runtime.") and "SetItem[" in arg:
                tail=il[max(0,i-20):i]
                # Distinguish sys.modules[qualified] from the source annotation mapping.
                target=tail[-8:]
                if (len(target)==8 and target[0]["Op"]=="ldstr" and target[0]["Arg"]=="modules"
                    and target[1]["Op"]=="call" and "PyPic::GetAttr[" in str(target[1]["Arg"])
                    and target[2]["Op"]=="stloc.s" and target[3]["Op"]=="ldstr" and target[3]["Arg"]=="p.leaf"
                    and target[4]["Op"]=="stloc.s" and target[5]["Op"]=="ldloc.s" and target[5]["Arg"]==target[2]["Arg"]
                    and target[6]["Op"]=="ldloc.s" and target[6]["Arg"]==target[4]["Arg"]):
                    mutations.append((m["Name"],x["Offset"],arg,[(q["Op"],q["Arg"]) for q in tail]))
    print("ACTUAL_NO_CONFLICT_PE",phase,data["Sha256"],rows,"old star",sites,"dotted mutation",mutations,flush=True)
    assert len(sites)==len(mutations)==1 and sites[0][0]==mutations[0][0] and mutations[0][1]<sites[0][1],(phase,sites,mutations)
def main():
    cli,cp39,cp312,star_reader,reader=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    with tempfile.TemporaryDirectory(prefix="ryu-package-cache-old-") as temp:
        w=Path(temp);src=w/"src";src.mkdir()
        for f,s in FILES.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
        entry=src/"entry.py";cp=[run([x,"-BS",entry],w) for x in (cp39,cp312)]
        print("CP_RAW",cp,{f:sha((src/f).read_bytes()) for f in FILES},flush=True)
        assert cp==[CP,CP],cp
        native=run([cli,"--native","run",entry],w);print("JIT_RAW",native,flush=True)
        out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w);print("BUILD_RAW",built,flush=True)
        assert built[0]==0 and list(out.rglob("*.ilc.rsp")),built
        pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
        errors=[]
        for phase,path in (("JIT",src/"__pycache__/entry/internal/entry.dll"),("ILC",pe)):
            try:audit(path,star_reader,reader,w,phase)
            except Exception:traceback.print_exc();errors.append(phase)
        assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
        folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
        moved=run([exe],empty,env);print("MOVED_RAW",moved,sha(exe.read_bytes()),flush=True)
        traces=[v.read_bytes().lower() for v in w.glob("trace.*")]
        assert sum(b"transferring control:" in v for v in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
        assert native==moved==EXPECTED and not errors,(native,moved,EXPECTED,errors)
        print("EXISTING_DOTTED_MUTATION_GUARD_BEFORE_OLD_STAR_NOT_CP",flush=True)
if __name__=="__main__":main()
