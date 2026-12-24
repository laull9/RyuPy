"""Test-only exact integrated v29 mixed owner diagnostic. No new module permission."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from hard_pe import registrations,callarg,ldc,ldftn,newobj
CASES={
  "ordered_star": {
    "files": {
      "origin.py": "payload=['original']\n_private=['private']\nword=None\n__all__=['payload','word']+['_private']\ndef namespace():\n    return globals()\n",
      "reader.py": "word=7\nfrom origin import *\ndef namespace():\n    return globals()\n",
      "entry.py": "import origin,reader,sys\nprint(origin.namespace() is origin.__dict__,reader.namespace() is reader.__dict__,reader.payload is origin.payload,reader.word,reader._private,'payload' in reader.namespace(),sys.modules['origin'] is origin)\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "control": False
  },
  "ordered_named": {
    "files": {
      "origin.py": "payload=['original']\n_private=['private']\nword=None\n__all__=['payload','word']+['_private']\ndef namespace():\n    return globals()\n",
      "reader.py": "word=7\nfrom origin import payload,word,_private\ndef namespace():\n    return globals()\n",
      "entry.py": "import origin,reader,sys\nprint(origin.namespace() is origin.__dict__,reader.namespace() is reader.__dict__,reader.payload is origin.payload,reader.word,reader._private,'payload' in reader.namespace(),sys.modules['origin'] is origin)\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "control": True
  },
  "unsafe_old_value": {
    "files": {
      "origin.py": "payload=['original']\n_private=['private']\nword=None\n__all__=['payload','word']+['_private']\ndef namespace():\n    return globals()\n",
      "reader.py": "word=[]\nfrom origin import *\ndef namespace():\n    return globals()\n",
      "entry.py": "import origin,reader,sys\nprint(origin.namespace() is origin.__dict__,reader.namespace() is reader.__dict__,reader.payload is origin.payload,reader.word,reader._private,'payload' in reader.namespace(),sys.modules['origin'] is origin)\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "control": False
  },
  "cache_substitution": {
    "files": {
      "origin.py": "payload=['original']\n_private=['private']\nword=None\n__all__=['payload','word']+['_private']\ndef namespace():\n    return globals()\n",
      "reader.py": "word=7\nfrom origin import *\ndef namespace():\n    return globals()\n",
      "entry.py": "import origin,replacement,sys\nsys.modules['origin']=replacement\nimport reader\nprint(sys.modules['origin'] is replacement, reader.payload is replacement.payload, reader.word,reader._private,reader.namespace() is reader.__dict__)\n",
      "replacement.py": "payload=['replacement']\n_private=['other']\nword=11\n__all__=['payload','word','_private']\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "control": False
  },
  "multi_late_retry": {
    "files": {
      "journal.py": "saved=[]\ndef remember(value):\n    saved.append(value)\n",
      "first.py": "tag='F'\nshared='old'\nitems=['source']\n__all__=['tag','shared','items']\ndef namespace():\n    return globals()\n",
      "second.py": "new='N'\nshared='new'\nfinal='T'\n__all__=['new','shared',23,'final']\ndef namespace():\n    return globals()\n",
      "reader.py": "import journal\njournal.remember(globals())\nshared=None\nfrom first import *\nfrom second import *\nfrom first import *\ndef namespace():\n    return globals()\n",
      "entry.py": "import journal,sys\ntry:\n    import reader\nexcept TypeError:\n    print('late type',len(journal.saved),'reader' in sys.modules,journal.saved[0]['new'],journal.saved[0]['shared'],'final' in journal.saved[0], [k for k in journal.saved[0] if not k.startswith('_')])\nimport first,second\nsaved=first\nsecond.__all__=['new','shared','missing','final']\ntry:\n    import reader\nexcept AttributeError:\n    print('late absent',len(journal.saved),'reader' in sys.modules,journal.saved[1]['new'],journal.saved[1]['shared'],'final' in journal.saved[1])\nsecond.__all__=['new','shared','final']\nimport reader\nprint(len(journal.saved),reader.shared,reader.final,reader.items is first.items,reader.namespace() is reader.__dict__,first.namespace() is first.__dict__,sys.modules['first'] is saved,journal.saved[0] is not reader.__dict__,journal.saved[1] is not reader.__dict__)\n"
    },
    "source": [
      "first",
      "second"
    ],
    "receiver": "reader",
    "control": False
  },
  "multi_named": {
    "files": {
      "journal.py": "saved=[]\ndef remember(value):\n    saved.append(value)\n",
      "first.py": "tag='F'\nshared='old'\nitems=['source']\n__all__=['tag','shared','items']\ndef namespace():\n    return globals()\n",
      "second.py": "new='N'\nshared='new'\nfinal='T'\n__all__=['new','shared',23,'final']\ndef namespace():\n    return globals()\n",
      "reader.py": "import journal\nshared=None\nfrom first import tag,shared,items\nfrom second import new,shared,final\nfrom first import tag,shared,items\ndef namespace():\n    return globals()\n",
      "entry.py": "import sys,first,second,reader\nprint(reader.shared,reader.final,reader.items is first.items,reader.namespace() is reader.__dict__,first.namespace() is first.__dict__,second.namespace() is second.__dict__,sys.modules['first'] is first)\n"
    },
    "source": [
      "first",
      "second"
    ],
    "receiver": "reader",
    "control": True
  },
  "active_source": {
    "files": {
      "origin.py": "head='early'\ndef namespace():\n    return globals()\nimport reader\ntail='late'\n",
      "reader.py": "from origin import *\ndef namespace():\n    return globals()\n",
      "entry.py": "import origin,reader,sys\nprint(reader.head,hasattr(reader,'tail'),origin.tail,origin.namespace() is origin.__dict__,reader.namespace() is reader.__dict__,sys.modules['origin'] is origin)\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "control": False
  }
}

def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()

def audit(pe,reader,w,name,phase,reported,desc):
    d=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)],cwd=w))
    regs,seals,methods=registrations(d)
    instances={};calls=[]
    for m in d["Methods"]:
        il=m["IL"]
        for i,x in enumerate(il):
            if "__init_functions" in m["Name"] and callarg(x,"RegisterInstanceSourceLocated"):
                t=il[i-9:i]
                assert [v["Op"] for v in t[:5]]==["ldstr","ldstr","ldstr","ldc.i8","ldstr"],(name,t)
                owner,pkg,file,kind,where=[v["Arg"] for v in t[:5]]
                assert owner not in regs and owner not in instances and t[6]["Op"]=="ldnull",t
                assert ldc(t[5])==0,(owner,t)
                execute=ldftn(t[7]);newobj(t[8],"PyModuleExecute");assert execute in methods
                assert int(kind)==(1 if phase=="JIT" else 2),(phase,owner,t)
                instances[owner]={"package":pkg,"file":file,"kind":int(kind),"where":where,"execute":execute,"register_call_offset":x["Offset"],"register_method":m["Name"]}
            if x["Op"]=="call" and any(k in str(x["Arg"]) for k in ("PyModuleInstances::","PyModules::Import","PyModules::PrepareHard","PyModules::ReadHard","PyModules::RegisterStock","PyModules::SealPackageFlowSite")):
                calls.append((m["Name"],x["Offset"],x["Arg"],[(v["Op"],v["Arg"]) for v in il[max(0,i-6):i]]))
    print("ACTUAL_HYBRID_PE_REGISTRATIONS",name,phase,d["Sha256"],json.dumps({"legacy":regs,"instance":instances,"seals":seals},sort_keys=True),flush=True)
    print("ACTUAL_HYBRID_CODE_CONTEXT_CALLS",name,phase,json.dumps(calls,ensure_ascii=False),flush=True)
    for owner,r in instances.items():
        assert r["file"]==owner+".py", (name,owner,r)
        site=methods[r["execute"]]["IL"]
        context_calls=[(x["Offset"],x["Arg"]) for x in site if x["Op"]=="call" and "PyModuleInstances::" in str(x["Arg"])]
        print("ACTUAL_INSTANCE_EXECUTE",name,phase,owner,r["execute"],context_calls,flush=True)
        assert context_calls, (name,owner,r)
    # A selected+compiled role is checked against actual generated registration, not assumed from source.
    for row in reported.get("modules",[]):
        if row["compiled"] and row["module"] != "__main__" and row["module"] in desc["source"]+[desc["receiver"]]:
            if row["execution"]=="InstanceGlobals":
                assert row["module"] in instances, (name,phase,row,instances)
    print("ACTUAL_HYBRID_ROLES",name,phase,[(x,"Instance" if x in instances else "Legacy" if x in regs else "no-registration") for x in desc["source"]+[desc["receiver"],"__main__"]],flush=True)

def actual_plan(probe,entry,w,aot):
    target=w/("probe-aot" if aot else "probe-jit")
    report=w/("aot-plan.json" if aot else "jit-plan.json")
    rc,o,e=run([probe,entry,target,report,"aot" if aot else "jit"],w)
    assert report.is_file(),(rc,o,e)
    d=json.loads(report.read_text())
    print("ACTUAL_MODULE_PLAN",entry.parent.name,"aot" if aot else "jit","status",rc,repr(o),repr(e),json.dumps(d,ensure_ascii=False),flush=True)
    return d

def main():
    cli,cp39,cp312,reader,probe=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    result={};audit_errors=[]
    for name,desc in CASES.items():
        files=desc["files"]
        with tempfile.TemporaryDirectory(prefix="ryu-hybrid-v29-") as temp:
            w=Path(temp);src=w/name;src.mkdir()
            for f,s in files.items():
                path=src/f;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(s)
            entry=src/"entry.py"
            cp=[run([p,"-BS",entry],w) for p in (cp39,cp312)]
            assert cp[0]==cp[1] and cp[0][0]==0 and cp[0][2]==b"",cp
            print("CP_RAW",name,cp,{f:sha((src/f).read_bytes()) for f in files},flush=True)
            # Exact driver transaction, independent of real CLI run and no authority changes.
            jp=actual_plan(probe,entry,w,False)
            jit=run([cli,"--native","run",entry],w);print("JIT_RAW",name,jit,flush=True)
            jt=src/"__pycache__/entry/internal/entry.dll";has_jit=jt.is_file()
            if has_jit:
                try:audit(jt,reader,w,name,"JIT",jp,desc)
                except Exception:traceback.print_exc();audit_errors.append((name,"JIT"))
            else:print("NO_JIT_PE",name,flush=True)
            out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w);print("BUILD_RAW",name,built,flush=True)
            ap=None
            if built[0]==0:
                assert list(out.rglob("*.ilc.rsp"))
                pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
                try:audit(pe,reader,w,name,"ILC",{},desc)
                except Exception:traceback.print_exc();audit_errors.append((name,"ILC"))
                assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
                # Delete every other build and source path before launching the independent moved file.
                folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe)
                shutil.rmtree(src);shutil.rmtree(out);shutil.rmtree(w/"probe-jit",ignore_errors=True)
                empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
                moved=run([exe],empty,env);print("MOVED_RAW",name,moved,sha(exe.read_bytes()),flush=True)
                traces=[v.read_bytes().lower() for v in w.glob("trace.*")]
                assert sum(b"transferring control:" in v for v in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
                aot="CP_EQUAL" if moved==cp[0] else "RUNTIME_DIFFERENCE"
            else:
                no_pe=not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll"))
                aot="STATIC_REFUSAL" if built[0]==1 and re.search(rb"\[E\d{4}\] Error",built[2]) and no_pe else "BUILD_DIFFERENCE"
                print("AOT_FAILURE_KIND",name,aot,"no_PE_or_ILC",no_pe,flush=True)
                if no_pe:ap=actual_plan(probe,entry,w,True)
            j="CP_EQUAL" if jit==cp[0] else ("STATIC_REFUSAL" if not has_jit and re.search(rb"\[E\d{4}\] Error",jit[2]) else "RUNTIME_DIFFERENCE")
            result[name]=dict(jit=j,aot=aot,jit_roles=jp.get("modules"),aot_failure_roles=ap.get("modules") if ap else None)
    print("HYBRID_NATIVE_V29_ACTUAL_BASELINE_NOT_COMPATIBILITY",json.dumps(result,sort_keys=True,ensure_ascii=False),"AUDIT_ERRORS",audit_errors,flush=True)
    assert not audit_errors
if __name__=="__main__":main()
