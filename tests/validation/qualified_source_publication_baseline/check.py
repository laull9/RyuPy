"""Test-only actual qualified source baseline; successful diagnostic is not compatibility."""
import hashlib,importlib.util,json,os,re,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from hard_pe import registrations,callarg,array_back,ldc,ldftn,newobj
CASES={
  "ordinary_qualified_old": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\nif True:\n token=['warm']\n flag=None\nelse:\n token=['other']\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf"
  },
  "ordinary_qualified_try": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf"
  },
  "ordinary_named_control": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import token,flag\n",
      "right.py": "from orchard.leaf import token,flag\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf"
  },
  "ordinary_qualified_hardlink": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\nif True:\n token=['warm']\n flag=None\nelse:\n token=['other']\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf",
    "link": [
      "hard",
      "orchard/leaf.py",
      "orchard/copy.py"
    ]
  },
  "ordinary_qualified_symlink": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\nif True:\n token=['warm']\n flag=None\nelse:\n token=['other']\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf",
    "link": [
      "symlink",
      "orchard/leaf.py",
      "orchard/copy.py"
    ]
  },
  "nested_qualified_retry": {
    "files": {
      "mesa/__init__.py": "print('mesa init')\n",
      "mesa/arc/__init__.py": "print('arc init')\n",
      "mesa/arc/journal.py": "attempt=0\n",
      "mesa/arc/leaf.py": "from . import journal as _journal\n_journal.attempt=_journal.attempt+1\nprint('attempt',_journal.attempt)\nbase=['base']\ntry:\n alpha=['prefix']\n if _journal.attempt==1: raise TypeError('retry')\n beta=None\nexcept ValueError:\n alpha=['other']\n beta=7\n",
      "first.py": "from mesa.arc.leaf import *\n",
      "second.py": "from mesa.arc.leaf import *\n",
      "entry.py": "import mesa,sys\nfrom mesa import arc\nfrom mesa.arc import journal\ntry: import first\nexcept TypeError: print('failed',journal.attempt,'mesa.arc.leaf' in sys.modules,'first' in sys.modules,hasattr(arc,'leaf'))\nimport first,second\nfrom mesa.arc import leaf\nprint(journal.attempt,first.base,first.alpha,second.beta,first.alpha is second.alpha,leaf.alpha is second.alpha,arc.leaf is leaf,sys.modules['mesa.arc.leaf'] is leaf)\n"
    },
    "source": "mesa.arc.leaf"
  },
  "nested_named_control": {
    "files": {
      "mesa/__init__.py": "print('mesa init')\n",
      "mesa/arc/__init__.py": "print('arc init')\n",
      "mesa/arc/journal.py": "attempt=0\n",
      "mesa/arc/leaf.py": "from . import journal as _journal\n_journal.attempt=_journal.attempt+1\nprint('attempt',_journal.attempt)\nbase=['base']\ntry:\n alpha=['prefix']\n if _journal.attempt==1: raise TypeError('retry')\n beta=None\nexcept ValueError:\n alpha=['other']\n beta=7\n",
      "first.py": "from mesa.arc.leaf import base,alpha,beta\n",
      "second.py": "from mesa.arc.leaf import base,alpha,beta\n",
      "entry.py": "import mesa,sys\nfrom mesa import arc\nfrom mesa.arc import journal\ntry: import first\nexcept TypeError: print('failed',journal.attempt,'mesa.arc.leaf' in sys.modules,'first' in sys.modules,hasattr(arc,'leaf'))\nimport first,second\nfrom mesa.arc import leaf\nprint(journal.attempt,first.base,first.alpha,second.beta,first.alpha is second.alpha,leaf.alpha is second.alpha,arc.leaf is leaf,sys.modules['mesa.arc.leaf'] is leaf)\n"
    },
    "source": "mesa.arc.leaf"
  },
  "package_receiver_old": {
    "files": {
      "pond/__init__.py": "print('pond init')\nfrom .leaf import *\n",
      "pond/leaf.py": "print('pond leaf')\nif True:\n value=['yes']\n other=None\nelse:\n value=['no']\n other=7\n",
      "entry.py": "import pond,sys\nfrom pond import leaf\nprint(pond.value,pond.other,pond.value is leaf.value,pond.leaf is leaf,sys.modules['pond.leaf'] is leaf)\n"
    },
    "source": "pond.leaf"
  },
  "package_receiver_try": {
    "files": {
      "pond/__init__.py": "print('pond init')\nfrom .leaf import *\n",
      "pond/leaf.py": "print('pond leaf')\ntry:\n value=['yes']\n raise ValueError('select')\nexcept ValueError:\n value=['caught']\n other=None\nelse:\n other=7\n",
      "entry.py": "import pond,sys\nfrom pond import leaf\nprint(pond.value,pond.other,pond.value is leaf.value,pond.leaf is leaf,sys.modules['pond.leaf'] is leaf)\n"
    },
    "source": "pond.leaf"
  },
  "relative_old_relay": {
    "files": {
      "beam/__init__.py": "print('beam init')\n",
      "beam/first.py": "base=['base']\nshared=['first']\n",
      "beam/last.py": "shared=['last']\nend=3\n",
      "beam/relay.py": "from .first import *\nif True:\n choice=['first']\nelse:\n choice=['other']\nfrom .last import *\n",
      "entry.py": "from beam.relay import *\nfrom beam import relay,first,last\nprint(base,shared,choice,end,base is first.base,shared is last.shared,choice is relay.choice)\n"
    },
    "source": "beam.relay"
  },
  "relative_try_relay": {
    "files": {
      "beam/__init__.py": "print('beam init')\n",
      "beam/first.py": "base=['base']\nshared=['first']\n",
      "beam/last.py": "shared=['last']\nend=3\n",
      "beam/relay.py": "from .first import *\ntry:\n choice=['first']\n raise ValueError('select')\nexcept ValueError:\n choice=['caught']\nfrom .last import *\n",
      "entry.py": "from beam.relay import *\nfrom beam import relay,first,last\nprint(base,shared,choice,end,base is first.base,shared is last.shared,choice is relay.choice)\n"
    },
    "source": "beam.relay"
  },
  "relative_try_relay_named": {
    "files": {
      "beam/__init__.py": "print('beam init')\n",
      "beam/first.py": "base=['base']\nshared=['first']\n",
      "beam/last.py": "shared=['last']\nend=3\n",
      "beam/relay.py": "from .first import *\ntry:\n choice=['first']\n raise ValueError('select')\nexcept ValueError:\n choice=['caught']\nfrom .last import *\n",
      "entry.py": "from beam.relay import base,shared,choice,end\nfrom beam import relay,first,last\nprint(base,shared,choice,end,base is first.base,shared is last.shared,choice is relay.choice)\n"
    },
    "source": "beam.relay"
  },
  "active_qualified_source": {
    "files": {
      "zone/__init__.py": "print('zone init')\n",
      "zone/leaf.py": "head=['head']\nfrom . import relay as _relay\ntry:\n tail=['tail']\nexcept ValueError:\n tail=['other']\n",
      "zone/relay.py": "from .leaf import *\nprint('relay prefix',head)\n",
      "entry.py": "from zone import leaf,relay\nprint(leaf.head is relay.head,leaf.tail,hasattr(relay,'tail'))\n"
    },
    "source": "zone.leaf"
  },
  "package_source_not_leaf": {
    "files": {
      "crest/__init__.py": "try:\n a=['a']\nexcept ValueError:\n a=['other']\n",
      "entry.py": "from crest import *\nimport crest\nprint(a,a is crest.a)\n"
    },
    "source": "crest"
  }
}

def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()

def audit(pe,reader,w,name,phase,source):
    d=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)],cwd=w))
    regs,seals,methods=registrations(d)
    print("ACTUAL_QUALIFIED_REGISTRATIONS",name,phase,d["Sha256"],regs,"hard_seals",seals,flush=True)
    ordinary=[];opens=[];records=[];sites={};site_calls=[];metadata=[]
    for m in d["Methods"]:
        il=m["IL"]
        for i,x in enumerate(il):
            q=next((k for k in ("ImportStar","ImportFlowStar","ImportHiddenFlowStar","ImportAnnotationFlowStar","ImportDeletionFlowStar") if callarg(x,k)),None)
            if q:
                start,keys=array_back(il,i-1);args=il[start-3:start+1]
                assert [v["Op"] for v in args[:3]]==["ldstr","ldstr","ldstr"],(name,args)
                owner,raw,pkg=[v["Arg"] for v in args[:3]]
                level=ldc(args[3]);resolved=importlib.util.resolve_name("."*level+raw,pkg) if level else raw
                assert owner in regs and m["Name"]==regs[owner]["init"],(name,owner,m["Name"],regs)
                assert resolved in regs,(name,owner,resolved,regs)
                ordinary.append((q,owner,raw,pkg,level,resolved,keys,x["Offset"],regs[owner]["init"],regs[resolved]["init"]))
            q=next((k for k in ("OpenFlowStar","OpenHiddenFlowStar","OpenAnnotationFlowStar","OpenDeletionFlowStar") if callarg(x,k)),None)
            if q:
                arg=il[i-1];assert arg["Op"]=="ldstr" and arg["Arg"] in regs and m["Name"]==regs[arg["Arg"]]["init"],(name,arg,m["Name"])
                opens.append((q,arg["Arg"],x["Offset"],m["Name"]))
            q=next((k for k in ("RecordFlowStar","RecordHiddenFlowStar","RecordAnnotationFlowStar","RecordDeletionFlowStar") if callarg(x,k)),None)
            if q:
                args=il[i-2:i];assert [v["Op"] for v in args]==["ldstr","ldstr"],args
                owner,key=[v["Arg"] for v in args]
                assert owner in regs and m["Name"]==regs[owner]["init"],(name,owner,key,m["Name"],regs)
                records.append((q,owner,key,x["Offset"],m["Name"],[(u["Op"],u["Arg"],u["Offset"]) for u in il[max(0,i-7):i]]))
            if callarg(x,"SealPackageFlowSite"):
                t=il[i-10:i]
                assert [v["Op"] for v in t]==["ldstr","ldnull","ldftn","newobj","ldc.i8","ldstr","ldnull","ldftn","newobj","ldc.i8"],t
                owner,src=t[0]["Arg"],t[5]["Arg"];site=int(t[4]["Arg"]);mode=int(t[9]["Arg"])
                assert ldftn(t[2])==regs[owner]["init"] and ldftn(t[7])==regs[src]["init"],(t,regs)
                newobj(t[3],"PyModuleInit");newobj(t[8],"PyModuleInit")
                assert (owner,site) not in sites
                assert regs[owner]["package"]==owner and regs[src]["package"]==owner and regs[owner]["file"]=="__init__.py",regs
                assert regs[src]["kind"]==regs[owner]["kind"]==(1 if phase=="JIT" else 2),regs
                sites[(owner,site)]=(src,mode)
            if callarg(x,"ImportPackageFlowStar"):
                t=il[i-3:i];assert t[0]["Op"]=="ldnull",t
                getter=ldftn(t[1]);newobj(t[2],"PyModuleGet")
                k,keys=array_back(il,i-4)
                assert [v["Op"] for v in il[k-3:k+1]]==["ldstr","ldc.i8","ldstr","ldc.i8"],il[k-3:k+1]
                owner,site,raw,level=[v["Arg"] for v in il[k-3:k+1]]
                assert int(level)==1 and getter==regs[owner]["getter"] and m["Name"]==regs[owner]["init"],(owner,m["Name"],getter,regs)
                site_calls.append((owner,int(site),raw,keys,x["Offset"],getter))
            if x["Op"]=="call" and any(k in str(x["Arg"]) for k in ("PrepareHardNamedFromList[","PrepareHardRelativeFromList[","ReadHardNamedFromList[","ImportModule[","ImportAttr[","ResolveRelative[","PrepareFrozenFromList[","RegisterInstanceSourceLocated[")):
                metadata.append((m["Name"],x["Offset"],x["Arg"],[(v["Op"],v["Arg"]) for v in il[max(0,i-11):i]]))
    assert {(owner,site) for owner,site,*_ in site_calls}==set(sites),(name,sites,site_calls)
    for owner,site,raw,keys,offset,getter in site_calls:assert sites[(owner,site)][0]==owner+"."+raw,(name,sites,site_calls)
    for key in regs:
        r=regs[key]
        if key!="__main__" and "." in key:
            parent=key.rsplit(".",1)[0]
            if parent in regs:assert regs[parent]["file"]=="__init__.py" and regs[parent]["package"]==parent,(name,key,regs)
    print("ACTUAL_QUALIFIED_SITES",name,phase,"ordinary",ordinary,"open",opens,"actual_records",records,"specific_sites",{str(k):v for k,v in sites.items()},"specific_calls",site_calls,"other_actual_import_calls",metadata,flush=True)
    print("ACTUAL_SOURCE_OWNER",name,phase,source,regs.get(source),flush=True)

def main():
    cli,cp39,cp312,reader=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    summary={};audit_errors=[]
    for name,desc in CASES.items():
        files=desc["files"];source=desc["source"]
        with tempfile.TemporaryDirectory(prefix="ryu-qualified-source-baseline-") as temp:
            w=Path(temp);src=w/"src";src.mkdir()
            for f,s in files.items():
                path=src/f;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(s)
            if "link" in desc:
                mode,file,copy=desc["link"]
                path,other=src/file,src/copy
                if mode=="hard":os.link(path,other)
                else:path.rename(other);path.symlink_to(other.name)
                print("PHYSICAL_LINK",name,mode,path.is_symlink(),path.stat().st_ino,other.stat().st_ino,path.stat().st_nlink,str(path.resolve()),flush=True)
            entry=src/"entry.py";cp=[run([p,"-BS",entry],w) for p in (cp39,cp312)]
            assert cp[0]==cp[1] and cp[0][0]==0 and cp[0][2]==b"",cp
            print("CP_RAW",name,cp,{f:sha((src/f).read_bytes()) for f in files},flush=True)
            code="import sys,runpy,json; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2]); m=sys.modules.get(sys.argv[3]); print('CP_ONLY_ORDER',json.dumps(None if m is None else [k for k in m.__dict__ if not k.startswith('_')]))"
            orders=[run([p,"-BS","-c",code,src,entry,source],w) for p in (cp39,cp312)]
            assert orders[0]==orders[1] and orders[0][0]==0 and not orders[0][2] and orders[0][1].startswith(cp[0][1]),orders
            print("CP_ONLY_SOURCE_NAMESPACE_ORDER",name,source,json.loads(orders[0][1][len(cp[0][1]):].split(maxsplit=1)[1]),flush=True)
            jit=run([cli,"--native","run",entry],w);print("JIT_RAW",name,jit,flush=True)
            jt=src/"__pycache__/entry/internal/entry.dll";has_jit=jt.is_file()
            if has_jit:
                try:audit(jt,reader,w,name,"JIT",source)
                except Exception:traceback.print_exc();audit_errors.append((name,"JIT"))
            else:print("NO_JIT_PE",name,flush=True)
            out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w);print("BUILD_RAW",name,built,flush=True)
            if built[0]==0:
                assert list(out.rglob("*.ilc.rsp"))
                pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
                try:audit(pe,reader,w,name,"ILC",source)
                except Exception:traceback.print_exc();audit_errors.append((name,"ILC"))
                assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
                folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
                empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
                moved=run([exe],empty,env);print("MOVED_RAW",name,moved,sha(exe.read_bytes()),flush=True)
                traces=[v.read_bytes().lower() for v in w.glob("trace.*")]
                assert sum(b"transferring control:" in v for v in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
                aot="CP_EQUAL" if moved==cp[0] else "RUNTIME_DIFFERENCE"
            else:
                no_pe=not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll"))
                aot="STATIC_REFUSAL" if built[0]==1 and re.search(rb"\[E\d{4}\] Error",built[2]) and no_pe else "BUILD_DIFFERENCE"
                print("AOT_FAILURE_KIND",name,aot,"no_PE_or_ILC",no_pe,flush=True)
            j="CP_EQUAL" if jit==cp[0] else ("STATIC_REFUSAL" if not has_jit and re.search(rb"\[E\d{4}\] Error",jit[2]) else "RUNTIME_DIFFERENCE")
            summary[name]=[j,aot]
    print("QUALIFIED_SOURCE_PUBLICATION_ACTUAL_BASELINE",json.dumps(summary,sort_keys=True),"AUDIT_ERRORS",audit_errors,flush=True)
    assert not audit_errors
if __name__=="__main__":main()
