"""Test-only exact integrated v29 mixed owner diagnostic. No new module permission."""
import ast,hashlib,json,os,re,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from hard_pe import registrations,callarg,ldc,ldftn,newobj
CASES={
  "a_no_globals_default": {
    "files": {
      "origin.py": "payload=['actual']\nfirst=8\n__all__=['payload']+['first']\ndef producer():\n    return first\n",
      "reader.py": "from origin import *\ndef read():\n    return payload,first\n",
      "entry.py": "import reader,origin\nanswer=reader.read()\nprint(answer[0] is origin.payload,answer[1])\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": False,
    "group": "A"
  },
  "a_no_globals_explicit": {
    "files": {
      "origin.py": "payload=['actual']\nfirst=8\n__all__=['payload']+['first']\ndef producer():\n    return first\n",
      "reader.py": "from origin import *\ndef read():\n    return payload,first\n",
      "entry.py": "import reader,origin\nanswer=reader.read()\nprint(answer[0] is origin.payload,answer[1])\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": True,
    "group": "A"
  },
  "a_source_only_default": {
    "files": {
      "origin.py": "payload=['actual']\nfirst=8\n__all__=['payload']+['first']\ndef producer():\n    return first\ndef _origin_namespace():\n    return globals()\n",
      "reader.py": "from origin import *\ndef read():\n    return payload,first\n",
      "entry.py": "import reader,origin\nanswer=reader.read()\nprint(answer[0] is origin.payload,answer[1])\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": False,
    "group": "A"
  },
  "a_source_only_explicit": {
    "files": {
      "origin.py": "payload=['actual']\nfirst=8\n__all__=['payload']+['first']\ndef producer():\n    return first\ndef _origin_namespace():\n    return globals()\n",
      "reader.py": "from origin import *\ndef read():\n    return payload,first\n",
      "entry.py": "import reader,origin\nanswer=reader.read()\nprint(answer[0] is origin.payload,answer[1])\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": True,
    "group": "A"
  },
  "a_receiver_only_default": {
    "files": {
      "origin.py": "payload=['actual']\nfirst=8\n__all__=['payload']+['first']\ndef producer():\n    return first\n",
      "reader.py": "from origin import *\ndef read():\n    return payload,first\ndef _reader_namespace():\n    return globals()\n",
      "entry.py": "import reader,origin\nanswer=reader.read()\nprint(answer[0] is origin.payload,answer[1])\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": False,
    "group": "A"
  },
  "a_receiver_only_explicit": {
    "files": {
      "origin.py": "payload=['actual']\nfirst=8\n__all__=['payload']+['first']\ndef producer():\n    return first\n",
      "reader.py": "from origin import *\ndef read():\n    return payload,first\ndef _reader_namespace():\n    return globals()\n",
      "entry.py": "import reader,origin\nanswer=reader.read()\nprint(answer[0] is origin.payload,answer[1])\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": True,
    "group": "A"
  },
  "a_both_actual_globals_explicit": {
    "files": {
      "origin.py": "payload=['actual']\nfirst=8\n__all__=['payload']+['first']\ndef producer():\n    return first\ndef _origin_namespace():\n    return globals()\n",
      "reader.py": "from origin import *\ndef read():\n    return payload,first\ndef _reader_namespace():\n    return globals()\n",
      "entry.py": "import reader,origin\nanswer=reader.read()\nprint(answer[0] is origin.payload,answer[1])\n"
    },
    "source": [
      "origin"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": True,
    "group": "A"
  },
  "b_warm_key_no_globals_default": {
    "files": {
      "alpha.py": "one=['live']\nshared='A'\ndef alpha_value():\n    return one\n",
      "beta.py": "two='B'\nshared='B'\ndef beta_value():\n    return two\n",
      "reader.py": "from alpha import *\nfrom beta import *\nfrom alpha import *\ndef result():\n    return one,two,shared,late\n",
      "entry.py": "import alpha,beta\nalpha.late=11\nimport reader\nanswer=reader.result()\nprint(answer[0] is alpha.one,answer[1],answer[2],answer[3])\n"
    },
    "source": [
      "alpha",
      "beta"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": False,
    "group": "B"
  },
  "b_warm_key_no_globals_explicit": {
    "files": {
      "alpha.py": "one=['live']\nshared='A'\ndef alpha_value():\n    return one\n",
      "beta.py": "two='B'\nshared='B'\ndef beta_value():\n    return two\n",
      "reader.py": "from alpha import *\nfrom beta import *\nfrom alpha import *\ndef result():\n    return one,two,shared,late\n",
      "entry.py": "import alpha,beta\nalpha.late=11\nimport reader\nanswer=reader.result()\nprint(answer[0] is alpha.one,answer[1],answer[2],answer[3])\n"
    },
    "source": [
      "alpha",
      "beta"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": True,
    "group": "B"
  },
  "b_both_actual_globals_explicit": {
    "files": {
      "alpha.py": "one=['live']\nshared='A'\ndef alpha_value():\n    return one\ndef _alpha_namespace():\n    return globals()\n",
      "beta.py": "two='B'\nshared='B'\ndef beta_value():\n    return two\ndef _beta_namespace():\n    return globals()\n",
      "reader.py": "from alpha import *\nfrom beta import *\nfrom alpha import *\ndef result():\n    return one,two,shared,late\ndef _reader_namespace():\n    return globals()\n",
      "entry.py": "import alpha,beta\nalpha.late=11\nimport reader\nanswer=reader.result()\nprint(answer[0] is alpha.one,answer[1],answer[2],answer[3])\n"
    },
    "source": [
      "alpha",
      "beta"
    ],
    "receiver": "reader",
    "receivers": [
      "reader"
    ],
    "flag": True,
    "group": "B"
  }
}

def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()

def audit(pe,reader,w,name,phase,reported,desc):
    d=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)],cwd=w))
    regs,seals,methods=registrations(d)
    instances={};calls=[];seals_actual=[];site_calls=[]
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
            if callarg(x,"BindReceiverStarSite","PyModuleInstances"):
                t=il[i-11:i]
                assert "__init_functions" in m["Name"],(name,phase,m["Name"])
                assert [v["Op"] for v in t]==["ldstr","ldnull","ldftn","newobj","ldc.i8","ldc.i8","ldc.i8","ldstr","ldnull","ldftn","newobj"],t
                owner,source=t[0]["Arg"],t[7]["Arg"]
                init_o,init_s=ldftn(t[2]),ldftn(t[9]);newobj(t[3],"PyModuleExecute");newobj(t[10],"PyModuleExecute")
                assert owner in instances and source in instances and instances[owner]["execute"]==init_o and instances[source]["execute"]==init_s,(name,t,instances)
                seals_actual.append((owner,int(t[4]["Arg"]),int(t[5]["Arg"]),int(t[6]["Arg"]),source,init_o,init_s,x["Offset"]))
            if callarg(x,"ImportReceiverStar","PyModuleInstances"):
                t=il[i-6:i]
                assert t[0]["Op"].startswith(("ldarg","ldloc")) and [v["Op"] for v in t[1:]]==["ldstr","ldc.i8","ldc.i8","ldc.i8","ldstr"],(name,m["Name"],t)
                site_calls.append((t[1]["Arg"],int(t[2]["Arg"]),int(t[3]["Arg"]),int(t[4]["Arg"]),t[5]["Arg"],m["Name"],t[0]["Op"],x["Offset"]))
            if x["Op"]=="call" and any(k in str(x["Arg"]) for k in ("PyModuleInstances::","PyModules::Import","PyModules::PrepareHard","PyModules::ReadHard","PyModules::RegisterStock","PyModules::SealPackageFlowSite")):
                calls.append((m["Name"],x["Offset"],x["Arg"],[(v["Op"],v["Arg"]) for v in il[max(0,i-6):i]]))
    expected=[]
    if desc["flag"]:
        for owner in desc["receivers"]:
            source_text=desc["files"][owner+".py"];lines=source_text.encode().splitlines(keepends=True)
            ordinal=0
            for node in ast.parse(source_text).body:
                if isinstance(node,ast.ImportFrom) and len(node.names)==1 and node.names[0].name=="*" and node.level==0:
                    begin=sum(len(line) for line in lines[:node.lineno-1])+node.col_offset
                    end=sum(len(line) for line in lines[:node.end_lineno-1])+node.end_col_offset
                    expected.append((owner,ordinal,begin,end,node.module));ordinal+=1
    assert sorted(x[:5] for x in seals_actual)==sorted(expected)==sorted(x[:5] for x in site_calls),(name,phase,expected,seals_actual,site_calls)
    assert len(set(x[:2] for x in seals_actual))==len(expected)
    for owner,ordinal,start,end,source,method,state,offset in site_calls:
        assert owner in instances and instances[owner]["execute"]==method,(name,site_calls,instances)
        assert source in instances and owner!=source
    print("ACTUAL_RECEIVER_SITE_TICKETS",name,phase,"expected_AST",expected,"cold_actual_delegate_seals",seals_actual,"actual_context_calls",site_calls,flush=True)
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
        if row["compiled"] and row["module"] != "__main__" and row["module"] in desc["source"]+desc["receivers"]:
            if row["execution"]=="InstanceGlobals":
                assert row["module"] in instances, (name,phase,row,instances)
    print("ACTUAL_HYBRID_ROLES",name,phase,[(x,"Instance" if x in instances else "Legacy" if x in regs else "no-registration") for x in desc["source"]+desc["receivers"]+["__main__"]],flush=True)

def actual_plan(probe,entry,w,aot,flag):
    target=w/("probe-aot" if aot else "probe-jit")
    report=w/("aot-plan.json" if aot else "jit-plan.json")
    rc,o,e=run([probe,entry,target,report,"aot" if aot else "jit","on" if flag else "off"],w)
    assert report.is_file(),(rc,o,e)
    d=json.loads(report.read_text())
    print("ACTUAL_MODULE_PLAN",entry.parent.name,"aot" if aot else "jit","status",rc,repr(o),repr(e),json.dumps(d,ensure_ascii=False),flush=True)
    return d

def main():
    cli,cp39,cp312,reader,probe=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    result={};audit_errors=[];oracles={}
    for name,desc in CASES.items():
        files=desc["files"]
        with tempfile.TemporaryDirectory(prefix="ryu-hybrid-receiver-") as temp:
            w=Path(temp);src=w/name;src.mkdir()
            for f,s in files.items():
                path=src/f;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(s)
            entry=src/"entry.py"
            cp=[run([p,"-BS",entry],w) for p in (cp39,cp312)]
            assert cp[0]==cp[1] and cp[0][0]==0 and cp[0][2]==b"",cp
            assert oracles.setdefault(desc["group"],cp[0])==cp[0],(name,cp,oracles)
            print("CP_RAW",name,cp,{f:sha((src/f).read_bytes()) for f in files},flush=True)
            # Exact driver transaction, independent of real CLI run and no authority changes.
            jp=actual_plan(probe,entry,w,False,desc["flag"])
            flags=["--experimental-native-star-receiver"] if desc["flag"] else []
            jit=run([cli,"--native",*flags,"run",entry],w);print("JIT_RAW",name,jit,flush=True)
            jt=src/"__pycache__/entry/internal/entry.dll";has_jit=jt.is_file()
            if has_jit:
                try:audit(jt,reader,w,name,"JIT",jp,desc)
                except Exception:traceback.print_exc();audit_errors.append((name,"JIT"))
            else:print("NO_JIT_PE",name,flush=True)
            out=w/"build";built=run([cli,"--native",*flags,"build",entry,"--onefile","-o",out],w);print("BUILD_RAW",name,built,flush=True)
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
                if no_pe:ap=actual_plan(probe,entry,w,True,desc["flag"])
            j="CP_EQUAL" if jit==cp[0] else ("STATIC_REFUSAL" if not has_jit and re.search(rb"\[E\d{4}\] Error",jit[2]) else "RUNTIME_DIFFERENCE")
            result[name]=dict(jit=j,aot=aot,flag=desc["flag"],group=desc["group"],jit_roles=jp.get("modules"),aot_failure_roles=ap.get("modules") if ap else None)
    print("OBSERVED_NATIVE_OWNER_DEMAND_BASELINE_NO_PROMOTION",json.dumps(result,sort_keys=True,ensure_ascii=False),"AUDIT_ERRORS",audit_errors,flush=True)
    assert not audit_errors
if __name__=="__main__":main()
