"""Actual exception path publication: baseline source prefix, cleanup, and existing ordinary try semantics."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from hard_pe import registrations,array_back,callarg,ldc
CASES={
  "prefix_normal": {
    "state.py": "stage=0\ndef first():\n print('first')\n if stage==1: raise ValueError('early')\n return ['normal-a']\ndef second():\n print('second')\n if stage==2: raise ValueError('late')\n return ['normal-b']\n",
    "leaf.py": "import state as _state\nbase=['base']\ntry:\n alpha=_state.first()\n beta=_state.second()\nexcept ValueError:\n print('caught')\n alpha=['fallback-a']\n beta=['fallback-b']\nend=3\n",
    "entry.py": "from leaf import *\nimport leaf\nprint(base,alpha,beta,end,alpha is leaf.alpha,beta is leaf.beta)\n"
  },
  "prefix_early": {
    "state.py": "stage=1\ndef first():\n print('first')\n if stage==1: raise ValueError('early')\n return ['normal-a']\ndef second():\n print('second')\n if stage==2: raise ValueError('late')\n return ['normal-b']\n",
    "leaf.py": "import state as _state\nbase=['base']\ntry:\n alpha=_state.first()\n beta=_state.second()\nexcept ValueError:\n print('caught')\n alpha=['fallback-a']\n beta=['fallback-b']\nend=3\n",
    "entry.py": "from leaf import *\nimport leaf\nprint(base,alpha,beta,end,alpha is leaf.alpha,beta is leaf.beta)\n"
  },
  "prefix_late": {
    "state.py": "stage=2\ndef first():\n print('first')\n if stage==1: raise ValueError('early')\n return ['normal-a']\ndef second():\n print('second')\n if stage==2: raise ValueError('late')\n return ['normal-b']\n",
    "leaf.py": "import state as _state\nbase=['base']\ntry:\n alpha=_state.first()\n beta=_state.second()\nexcept ValueError:\n print('caught')\n alpha=['fallback-a']\n beta=['fallback-b']\nend=3\n",
    "entry.py": "from leaf import *\nimport leaf\nprint(base,alpha,beta,end,alpha is leaf.alpha,beta is leaf.beta)\n"
  },
  "no_star_prefix": {
    "state.py": "stage=2\ndef first():\n print('first')\n if stage==1: raise ValueError('early')\n return ['normal-a']\ndef second():\n print('second')\n if stage==2: raise ValueError('late')\n return ['normal-b']\n",
    "leaf.py": "import state as _state\nbase=['base']\ntry:\n alpha=_state.first()\n beta=_state.second()\nexcept ValueError:\n print('caught')\n alpha=['fallback-a']\n beta=['fallback-b']\nend=3\n",
    "entry.py": "import leaf\nprint(leaf.base,leaf.alpha,leaf.beta,leaf.end)\n"
  },
  "retry_and_warm": {
    "journal.py": "attempts=0\n",
    "leaf.py": "import journal as _journal\n_journal.attempts=_journal.attempts+1\nprint('attempt',_journal.attempts)\nbase=['base']\ndef _value():\n if _journal.attempts==1: raise TypeError('unexpected')\n return ['again']\ntry:\n alpha=_value()\nexcept ValueError:\n alpha=['caught']\nbeta=['stable']\n",
    "left.py": "from leaf import *\n",
    "right.py": "from leaf import *\n",
    "entry.py": "import journal,sys\ntry: import left\nexcept TypeError: print('failed',journal.attempts,'leaf' in sys.modules,'left' in sys.modules)\nimport left,leaf\nsaved=leaf\nold=left.alpha\nleaf.alpha=['warm']\nimport right\nprint(journal.attempts,old,left.alpha,right.alpha,right.beta,old is left.alpha,right.alpha is leaf.alpha,sys.modules['leaf'] is saved)\n"
  },
  "multi_normal": {
    "state.py": "stage=0\ndef choose():\n print('choose',stage)\n if stage==1: raise ValueError('value')\n if stage==2: raise TypeError('type')\n return ['normal']\n",
    "leaf.py": "import state as _state\nbase=1\ntry:\n choice=_state.choose()\nexcept ValueError:\n choice=['value']\n end=2\nexcept TypeError:\n choice=['type']\n end=3\nelse:\n end=4\n",
    "entry.py": "from leaf import *\nprint(base,choice,end)\n"
  },
  "multi_value": {
    "state.py": "stage=1\ndef choose():\n print('choose',stage)\n if stage==1: raise ValueError('value')\n if stage==2: raise TypeError('type')\n return ['normal']\n",
    "leaf.py": "import state as _state\nbase=1\ntry:\n choice=_state.choose()\nexcept ValueError:\n choice=['value']\n end=2\nexcept TypeError:\n choice=['type']\n end=3\nelse:\n end=4\n",
    "entry.py": "from leaf import *\nprint(base,choice,end)\n"
  },
  "multi_type": {
    "state.py": "stage=2\ndef choose():\n print('choose',stage)\n if stage==1: raise ValueError('value')\n if stage==2: raise TypeError('type')\n return ['normal']\n",
    "leaf.py": "import state as _state\nbase=1\ntry:\n choice=_state.choose()\nexcept ValueError:\n choice=['value']\n end=2\nexcept TypeError:\n choice=['type']\n end=3\nelse:\n end=4\n",
    "entry.py": "from leaf import *\nprint(base,choice,end)\n"
  },
  "divergent_early": {
    "state.py": "stage=1\ndef value():\n if stage==1: raise ValueError('early')\n return 1\ndef fail():\n if stage==2: raise ValueError('late')\n",
    "leaf.py": "import state as _state\ntry:\n alpha=_state.value()\n _state.fail()\n beta=2\nexcept ValueError:\n beta=3\n alpha=4\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  },
  "divergent_late": {
    "state.py": "stage=2\ndef value():\n if stage==1: raise ValueError('early')\n return 1\ndef fail():\n if stage==2: raise ValueError('late')\n",
    "leaf.py": "import state as _state\ntry:\n alpha=_state.value()\n _state.fail()\n beta=2\nexcept ValueError:\n beta=3\n alpha=4\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  },
  "handler_binding": {
    "leaf.py": "base=1\ntry:\n raise ValueError('x')\nexcept ValueError as caught:\n choice=str(caught)\n",
    "entry.py": "from leaf import *\nprint(base,choice)\n"
  },
  "finally_boundary": {
    "leaf.py": "base=1\ntry:\n choice=2\nfinally:\n end=3\n",
    "entry.py": "from leaf import *\nprint(base,choice,end)\n"
  },
  "relay_try_control": {
    "first.py": "base=1\nshared=['first']\n",
    "second.py": "shared=['second']\nend=3\n",
    "switch.py": "def attempt():\n print('attempt raises')\n raise ValueError('transient')\n",
    "relay.py": "from first import *\nimport switch as _switch\ntry:\n _switch.attempt()\n choice=['normal']\nexcept ValueError:\n choice=['fallback']\nfrom second import *\n",
    "entry.py": "import relay\nprint(relay.base,relay.shared,relay.choice,relay.end)\n"
  },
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
  },
  "try_relay_normal": {
    "first.py": "base=1\nshared=['first']\n",
    "second.py": "shared=['second']\nend=3\n",
    "switch.py": "def attempt():\n print('attempt normal')\n",
    "relay.py": "from first import *\nimport switch as _switch\ntry:\n _switch.attempt()\n choice=['normal']\nexcept ValueError:\n choice=['fallback']\nfrom second import *\n",
    "entry.py": "from relay import *\nprint(base,shared,choice,end)\n"
  },
  "try_relay_exception": {
    "first.py": "base=1\nshared=['first']\n",
    "second.py": "shared=['second']\nend=3\n",
    "switch.py": "def attempt():\n print('attempt raises')\n raise ValueError('transient')\n",
    "relay.py": "from first import *\nimport switch as _switch\ntry:\n _switch.attempt()\n choice=['normal']\nexcept ValueError:\n choice=['fallback']\nfrom second import *\n",
    "entry.py": "from relay import *\nprint(base,shared,choice,end)\n"
  },
  "ordered_warm_mixed": {
    "first.py": "print('first init')\nalpha=['A']\nshared=['first']\n",
    "second.py": "print('second init')\nif True:\n shared=['B']\n beta=2\nelse:\n shared=['other']\n beta=3\n",
    "relay.py": "from first import *\nsaved=shared\nfrom second import *\nmiddle=shared\nfrom first import *\n",
    "entry.py": "import first,second,sys\nold=first.shared\nsecond.shared=['warm']\nfrom relay import *\nimport relay\nprint(alpha,shared,saved,middle,beta,shared is old,saved is old,middle is second.shared,relay is sys.modules['relay'])\n"
  },
  "class_identity": {
    "first.py": "class Mark:\n def read(self): return 'first'\n",
    "second.py": "class Mark:\n def read(self): return 'second'\n",
    "relay.py": "from first import *\nFirst=Mark\nfrom second import *\nSecond=Mark\nfrom first import *\n",
    "entry.py": "from relay import *\nimport first,second\nprint(First is first.Mark,Second is second.Mark,Mark is First,First().read(),Second().read(),Mark().read())\n"
  },
  "class_static_consumer": {
    "first.py": "class Mark:\n def read(self): return 'first'\n",
    "second.py": "class Mark:\n def read(self): return 'second'\n",
    "relay.py": "from first import *\nFirst=Mark\nfrom second import *\nSecond=Mark\nfrom first import *\n",
    "entry.py": "from relay import *\nclass Derived(Mark): pass\nprint(Derived().read(),Derived.__bases__[0] is First)\n"
  },
  "active_source_cycle": {
    "leaf.py": "head=1\nimport relay as _relay\ntail=2\n",
    "relay.py": "from leaf import *\nprint('relay',head)\n",
    "entry.py": "import leaf,relay,sys\nprint(leaf.tail,hasattr(relay,'tail'),sys.modules['leaf'] is leaf)\n"
  },
  "partial_multi_target": {
    "leaf.py": "_bad=[]\ntry:\n alpha=_bad[0]=['first']\nexcept IndexError:\n print('prefix',alpha)\n alpha=['fallback']\n beta=2\nelse:\n beta=3\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  },
  "nested_try": {
    "state.py": "def first():\n print('inner raises')\n raise ValueError('inner')\ndef second():\n print('outer raises')\n raise TypeError('outer')\n",
    "leaf.py": "import state as _state\ntry:\n try:\n  alpha=_state.first()\n except ValueError:\n  print('inner caught')\n  alpha=['inner']\n beta=_state.second()\nexcept TypeError:\n print('outer caught',alpha)\n alpha=['outer']\n beta=['fallback']\n",
    "entry.py": "from leaf import *\nprint(alpha,beta)\n"
  },
  "static_new_consumer": {
    "origin.py": "class First: pass\nclass Second: pass\n",
    "leaf.py": "from origin import First as _First,Second as _Second\ntry:\n Base=_First\nexcept ValueError:\n Base=_Second\n",
    "entry.py": "from leaf import *\nclass Derived(Base): pass\nprint(Derived.__bases__[0] is Base)\n"
  },
  "recursive_new_try": {
    "first.py": "try:\n value=1\nexcept ValueError:\n value=2\n",
    "relay.py": "from first import *\ntry:\n extra=3\nexcept ValueError:\n extra=4\n",
    "entry.py": "from relay import *\nprint(value,extra)\n"
  },
  "inside_try_star": {
    "first.py": "value=1\n",
    "leaf.py": "try:\n from first import *\nexcept ValueError:\n value=2\n",
    "entry.py": "from leaf import *\nprint(value)\n"
  },
  "new_alias_overlap": {
    "other.py": "choice=1\n",
    "leaf.py": "try:\n choice=2\nexcept ValueError:\n choice=3\n",
    "entry.py": "from other import choice\nfrom leaf import *\nprint(choice)\n"
  },
  "package_receiving_guard": {
    "leaf.py": "try:\n value=1\nexcept ValueError:\n value=2\n",
    "pkg/__init__.py": "from leaf import *\n",
    "entry.py": "import pkg\nprint(pkg.value)\n"
  }
}
NEW={"prefix_normal","prefix_early","prefix_late","retry_and_warm","multi_normal","multi_value","multi_type",
"direct_caught","direct_first","branch_caught_true","branch_caught_false","branch_unhandled_retry",
"try_relay_normal","try_relay_exception","partial_multi_target","nested_try"}
OLD={"no_star_prefix","relay_try_control","direct_control","ordered_warm_mixed","class_identity","class_static_consumer"}
CYCLE={"active_source_cycle"}
STATIC=set(CASES)-NEW-OLD-CYCLE
RELAY={"try_relay_normal","try_relay_exception","relay_try_control","ordered_warm_mixed","class_identity","class_static_consumer","active_source_cycle","recursive_new_try"}

def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()
def audit(pe,reader,w,phase,name,order):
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
    if name not in NEW:
        if name in STATIC:raise AssertionError(("static guard produced PE",name))
        return
    source="relay" if name in RELAY else "leaf"
    reg=regs[source];m=methods[reg["init"]];il=m["IL"];getter=methods[reg["getter"]]["IL"]
    assert [x[0] for x in opens if x[1]==source]==["OpenFlowStar"],(name,opens)
    consumes=[x for x in imports if x[2]==source]
    expected={"left","right"} if name=="retry_and_warm" else ({"reader"} if name=="branch_unhandled_retry" else {"__main__"})
    assert {x[1] for x in consumes}==expected and len(consumes)==len(expected),(name,consumes)
    assert all(x[0]=="ImportFlowStar" and x[4]==order and x[7]==reg["init"] for x in consumes),(name,consumes,order)
    if name in {"try_relay_normal","try_relay_exception"}:
        edges=[x for x in imports if x[1]==source]
        assert [(x[0],x[2],x[4]) for x in edges]==[("ImportStar","first",["base","shared"]),("ImportStar","second",["shared","end"])],edges
    stores=[]
    for i,x in enumerate(il):
        if not callarg(x,"RecordFlowStar"):continue
        key=il[i-1]["Arg"];assert il[i-2]["Op"]=="ldstr" and il[i-2]["Arg"]==source,(name,il[i-5:i+1])
        actual_store=il[i-3]
        assert actual_store["Op"]=="stsfld",(name,key,il[i-8:i+1])
        field=actual_store["Arg"]
        hits=[j for j,v in enumerate(getter) if v["Op"]=="ldstr" and v["Arg"]==key and j>0 and getter[j-1]["Op"]=="ldarg.0" and "SameName[" in str(getter[j+1]["Arg"])]
        assert len(hits)==1 and any(o["Op"]=="ldsfld" and o["Arg"]==field for o in getter[hits[0]+1:hits[0]+14]),(name,key,field,hits)
        stores.append((key,actual_store["Offset"],x["Offset"],field))
    assert stores,(name,m["Name"])
    catch=[h for h in m["EH"] if h["Kind"]=="Catch"]
    def protected(offset,h):return h["TryOffset"]<=offset<h["TryOffset"]+h["TryLength"]
    thrown=[x["Offset"] for x in il if x["Op"]=="throw" or (x["Op"]=="call" and "RaisePrepare" in str(x["Arg"]))]
    witnesses=[h for h in catch if (any(protected(x[2],h) for x in stores) or any(protected(x,h) for x in thrown)) and any(not protected(x[2],h) for x in stores)]
    print("ACTUAL_EXCEPTION_PUBLICATION_PE",name,phase,m["Name"],"EH",m["EH"],"witnesses",witnesses,"actual_store_and_record",stores,"thrown",thrown,"ordered_reads",consumes,flush=True)
    assert witnesses,(name,catch,stores,thrown)
    if name=="nested_try":assert len({(h["TryOffset"],h["TryLength"]) for h in witnesses})>=2,(name,witnesses)
    if name=="partial_multi_target":
        setitem=[x["Offset"] for x in il if callarg(x,"SetItem","PyOps")]
        alpha=[x for x in stores if x[0]=="alpha"]
        assert len(setitem)==1 and len(alpha)==2 and alpha[0][2]<setitem[0]<alpha[1][2],(setitem,alpha)
        assert any(protected(alpha[0][2],h) and protected(setitem[0],h) for h in witnesses),(name,witnesses,alpha,setitem)
        print("ACTUAL_PARTIAL_TARGET_WRITE_BEFORE_THROW",phase,alpha,setitem,flush=True)

def main():
    cli,cp39,cp312,reader=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    role="candidate"
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    summary={};audit_errors=[]
    for name,files in CASES.items():
        with tempfile.TemporaryDirectory(prefix="ryu-complex-relay-") as temp:
            w=Path(temp);src=w/"src";src.mkdir()
            for f,s in files.items():
                path=src/f;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(s)
            entry=src/"entry.py";cp=[run([p,"-BS",entry],w) for p in (cp39,cp312)]
            assert cp[0]==cp[1] and cp[0][0]==0 and cp[0][2]==b"",cp
            print("CP_RAW",role,name,cp,{f:sha((src/f).read_bytes()) for f in files},flush=True)
            code="import sys,runpy,json; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2]); m=sys.modules.get(sys.argv[3]); print('CP_ONLY_ORDER',json.dumps(None if m is None else [k for k in m.__dict__ if not k.startswith('_')]))"
            orders=[run([p,"-BS","-c",code,src,entry,("relay" if name in RELAY else "leaf")],w) for p in (cp39,cp312)]
            assert orders[0]==orders[1] and orders[0][0]==0 and not orders[0][2] and orders[0][1].startswith(cp[0][1]),orders
            order=json.loads(orders[0][1][len(cp[0][1]):].split(maxsplit=1)[1])
            print("CP_ONLY_SOURCE_NAMESPACE_ORDER",role,name,order,flush=True)
            jit=run([cli,"--native","run",entry],w);print("JIT_RAW",role,name,jit,flush=True)
            jt=src/"__pycache__/entry/internal/entry.dll";has_jit=jt.is_file()
            if has_jit:
                try:audit(jt,reader,w,"JIT",name,order)
                except Exception:traceback.print_exc();audit_errors.append((name,"JIT"))
            else:print("NO_JIT_PE",role,name,flush=True)
            out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w);print("BUILD_RAW",role,name,built,flush=True)
            if built[0]==0:
                assert list(out.rglob("*.ilc.rsp"))
                pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
                try:audit(pe,reader,w,"ILC",name,order)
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
    print("EXCEPTION_PUBLICATION_ACTUAL_GATE",role,json.dumps(summary,sort_keys=True),"AUDIT_ERRORS",audit_errors,flush=True)
    assert all(summary[n]==["CP_EQUAL","CP_EQUAL"] for n in NEW|OLD),summary
    assert all(summary[n]==["STATIC_REFUSAL","STATIC_REFUSAL"] for n in STATIC),summary
    assert summary["active_source_cycle"]==["RUNTIME_DIFFERENCE","RUNTIME_DIFFERENCE"]
    assert not audit_errors
if __name__=="__main__":main()
