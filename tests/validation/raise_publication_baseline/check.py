"""Actual exception path publication: baseline source prefix, cleanup, and existing ordinary try semantics."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from hard_pe import registrations,array_back,callarg,ldc
CASES={
  "direct_caught": {
    "leaf.py": "base=1\ntry:\n alpha=2\n raise ValueError('x')\nexcept ValueError:\n print('caught',alpha)\n alpha=2\n beta=3\nend=4\n",
    "entry.py": "from leaf import *\nprint(base,alpha,beta,end)\n"
  },
  "direct_control": {
    "leaf.py": "base=1\ntry:\n alpha=2\n raise ValueError('x')\nexcept ValueError:\n print('caught',alpha)\n alpha=2\n beta=3\nend=4\n",
    "entry.py": "import leaf\nprint(leaf.base,leaf.alpha,leaf.beta,leaf.end)\n"
  },
  "direct_first": {
    "leaf.py": "try:\n raise ValueError('x')\nexcept ValueError:\n alpha=1\n beta=2\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  },
  "branch_caught_true": {
    "state.py": "flag=True\n",
    "leaf.py": "from state import flag as _flag\ntry:\n alpha=1\n if _flag: raise ValueError('x')\n beta=2\nexcept ValueError:\n alpha=3\n beta=4\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  },
  "branch_caught_false": {
    "state.py": "flag=False\n",
    "leaf.py": "from state import flag as _flag\ntry:\n alpha=1\n if _flag: raise ValueError('x')\n beta=2\nexcept ValueError:\n alpha=3\n beta=4\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  },
  "branch_unhandled_retry": {
    "journal.py": "attempt=0\n",
    "leaf.py": "import journal as _j\n_j.attempt=_j.attempt+1\nprint('attempt',_j.attempt)\ntry:\n alpha=['prefix']\n if _j.attempt==1: raise TypeError('retry')\n beta=['ok']\nexcept ValueError:\n alpha=['other']\n beta=['other']\n",
    "reader.py": "from leaf import *\n",
    "entry.py": "import journal,sys\ntry: import reader\nexcept TypeError: print('failed',journal.attempt,'leaf' in sys.modules,'reader' in sys.modules)\nimport reader,leaf\nprint(journal.attempt,reader.alpha,reader.beta,reader.alpha is leaf.alpha)\n"
  },
  "no_success": {
    "leaf.py": "try:\n print('prefix')\n raise TypeError('uncaught')\nexcept ValueError:\n raise RuntimeError('no successful path')\n",
    "reader.py": "from leaf import *\n",
    "entry.py": "import sys\ntry: import reader\nexcept TypeError: print('failed','leaf' in sys.modules,'reader' in sys.modules)\n"
  },
  "divergent_raise_early": {
    "state.py": "flag=True\n",
    "leaf.py": "from state import flag as _flag\ntry:\n if _flag: raise ValueError('early')\n alpha=1\n raise ValueError('late')\nexcept ValueError:\n beta=3\n alpha=4\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  },
  "divergent_raise_late": {
    "state.py": "flag=False\n",
    "leaf.py": "from state import flag as _flag\ntry:\n if _flag: raise ValueError('early')\n alpha=1\n raise ValueError('late')\nexcept ValueError:\n beta=3\n alpha=4\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  }
}
def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()
def audit(pe,reader,w,phase,name):
    d=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)],cwd=w))
    regs,_,methods=registrations(d)
    imports=[];opens=[];records=[];class_calls=[]
    for m in d["Methods"]:
        il=m["IL"]
        for i,x in enumerate(il):
            import_name=next((k for k in ("ImportStar","ImportFlowStar","ImportHiddenFlowStar","ImportAnnotationFlowStar","ImportDeletionFlowStar") if callarg(x,k)),None)
            if import_name:
                j,keys=array_back(il,i-1);args=il[j-3:j+1]
                assert [v["Op"] for v in args[:3]]==["ldstr","ldstr","ldstr"],(name,args)
                owner,source,pkg=[v["Arg"] for v in args[:3]]
                assert owner in regs and source in regs and m["Name"]==regs[owner]["init"] and not pkg,(phase,owner,source,pkg,regs)
                imports.append((import_name,owner,source,ldc(args[3]),keys,x["Offset"],regs[owner]["init"],regs[source]["init"]))
            open_name=next((k for k in ("OpenFlowStar","OpenHiddenFlowStar","OpenAnnotationFlowStar","OpenDeletionFlowStar") if callarg(x,k)),None)
            if open_name:
                arg=il[i-1];assert arg["Op"]=="ldstr" and arg["Arg"] in regs and m["Name"]==regs[arg["Arg"]]["init"],(phase,arg)
                opens.append((open_name,arg["Arg"],x["Offset"]))
            if callarg(x,"RecordFlowStar") or callarg(x,"RecordDeletionFlowStar"):
                args=il[i-2:i];assert [v["Op"] for v in args]==["ldstr","ldstr"],args
                records.append((x["Arg"],args[0]["Arg"],args[1]["Arg"],x["Offset"],m["Name"]))
            if x["Op"]=="call" and any(k in str(x["Arg"]) for k in ("PrepareSiblingClass[","CaptureLinkedNamespaceValue[","CaptureLinkedQualifiedBase[","RequireFrozenCallableValue[")):
                class_calls.append((m["Name"],x["Offset"],x["Arg"]))
    print("ACTUAL_RELAY_PE",name,phase,d["Sha256"],"ordinary_registrations",{n:(r["kind"],r["init"],r["getter"]) for n,r in regs.items()},"imports",imports,"opens",opens,"records",records,"static_class_calls",class_calls,flush=True)
def main():
    cli,cp39,cp312,reader=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    role="accepted-04f62"
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    summary={};audit_errors=[]
    for name,files in CASES.items():
        with tempfile.TemporaryDirectory(prefix="ryu-complex-relay-") as temp:
            w=Path(temp);src=w/"src";src.mkdir()
            for f,s in files.items():(src/f).write_text(s)
            entry=src/"entry.py";cp=[run([p,"-BS",entry],w) for p in (cp39,cp312)]
            assert cp[0]==cp[1] and cp[0][0]==0 and cp[0][2]==b"",cp
            print("CP_RAW",role,name,cp,{f:sha((src/f).read_bytes()) for f in files},flush=True)
            code="import sys,runpy,json; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2]); m=sys.modules.get(sys.argv[3]); print('CP_ONLY_ORDER',json.dumps(None if m is None else [k for k in m.__dict__ if not k.startswith('_')]))"
            orders=[run([p,"-BS","-c",code,src,entry,"leaf"],w) for p in (cp39,cp312)]
            assert orders[0]==orders[1] and orders[0][0]==0 and not orders[0][2] and orders[0][1].startswith(cp[0][1]),orders
            order=json.loads(orders[0][1][len(cp[0][1]):].split(maxsplit=1)[1])
            print("CP_ONLY_SOURCE_NAMESPACE_ORDER",role,name,order,flush=True)
            jit=run([cli,"--native","run",entry],w);print("JIT_RAW",role,name,jit,flush=True)
            jt=src/"__pycache__/entry/internal/entry.dll";has_jit=jt.is_file()
            if has_jit:
                try:audit(jt,reader,w,"JIT",name)
                except Exception:traceback.print_exc();audit_errors.append((name,"JIT"))
            else:print("NO_JIT_PE",role,name,flush=True)
            out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w);print("BUILD_RAW",role,name,built,flush=True)
            if built[0]==0:
                assert list(out.rglob("*.ilc.rsp"))
                pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
                try:audit(pe,reader,w,"ILC",name)
                except Exception:traceback.print_exc();audit_errors.append((name,"ILC"))
                assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
                folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
                empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
                moved=run([exe],empty,env);print("MOVED_RAW",role,name,moved,sha(exe.read_bytes()),flush=True)
                traces=[v.read_bytes().lower() for v in w.glob("trace.*")]
                assert sum(b"transferring control:" in v for v in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
                aot="CP_EQUAL" if moved==cp[0] else "RUNTIME_DIFFERENCE"
            else:
                assert built[0]==1 and re.search(rb"\[E\d{4}\] Error",built[2]) and not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll")),(name,built)
                aot="STATIC_REFUSAL";print("NO_AOT_PE_OR_ILC",role,name,flush=True)
            j="CP_EQUAL" if jit==cp[0] else ("STATIC_REFUSAL" if not has_jit and re.search(rb"\[E\d{4}\] Error",jit[2]) else "RUNTIME_DIFFERENCE")
            summary[name]=[j,aot]
    print("RAISE_PUBLICATION_BASELINE_NOT_SCORE",role,json.dumps(summary,sort_keys=True),"AUDIT_ERRORS",audit_errors,flush=True)
    assert not audit_errors
if __name__=="__main__":main()
