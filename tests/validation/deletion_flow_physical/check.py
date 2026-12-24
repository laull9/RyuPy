"""Default-native ordinary module delete/reinsert baseline; not a compatibility claim."""
import ast,hashlib,json,os,re,shutil,subprocess,sys,tempfile,traceback
from collections import Counter
from hard_pe import registrations,array_back,local_index,callarg,ldc
from pathlib import Path
CASES={
  "typed_multi_delete": {
    "files": {"leaf.py": "one=1\ntwo=2\nthree=3\ndel one,three\none=4\n", "entry.py": "from leaf import *\nprint(two,one)\n"},
    "order": ["two","one"]
  },

  "no_star_deleted": {
    "files": {
      "leaf.py": "alpha=['first']\nbeta=['second']\ndel alpha\nalpha=['again']\ngone=9\ndel gone\n",
      "entry.py": "import leaf\nprint(leaf.alpha,leaf.beta,hasattr(leaf,'gone'))\n"
    },
    "order": [
      "beta",
      "alpha"
    ]
  },
  "straight_reinsert": {
    "files": {
      "leaf.py": "alpha=['first']\nbeta=['second']\ndel alpha\nalpha=['again']\ngone=9\ndel gone\n",
      "entry.py": "from leaf import *\nimport leaf\nprint(alpha,beta,alpha is leaf.alpha,beta is leaf.beta,hasattr(leaf,'gone'))\n"
    },
    "order": [
      "beta",
      "alpha"
    ]
  },
  "final_delete": {
    "files": {
      "leaf.py": "alpha=['first']\nbeta=['second']\ndel alpha\n",
      "entry.py": "alpha='keep'\nfrom leaf import *\nimport leaf\nprint(alpha,beta,hasattr(leaf,'alpha'))\n"
    },
    "order": [
      "beta"
    ]
  },
  "private_old_flow": {
    "files": {
      "leaf.py": "alpha=1\nif True:\n beta=2\nelse:\n beta=3\n_scratch=1\ndel _scratch\n",
      "entry.py": "from leaf import *\nprint(alpha,beta)\n"
    },
    "order": [
      "alpha",
      "beta"
    ]
  },
  "explicit_old": {
    "files": {
      "leaf.py": "alpha=['first']\nbeta=['second']\ndel alpha\nalpha=['again']\ngone=9\ndel gone\n__all__=['alpha','beta','alpha']\n",
      "entry.py": "from leaf import *\nimport leaf\nprint(alpha,beta,alpha is leaf.alpha,hasattr(leaf,'gone'))\n"
    },
    "order": [
      "beta",
      "alpha"
    ]
  },
  "same_order_true": {
    "files": {
      "state.py": "flag=True\n",
      "leaf.py": "from state import flag as _flag\nalpha=['first']\nbeta=['second']\nif _flag:\n del alpha\n alpha=['left']\nelse:\n del alpha\n alpha=['right']\nprint('leaf',alpha)\n",
      "entry.py": "from leaf import *\nprint(alpha,beta)\n"
    },
    "order": [
      "beta",
      "alpha"
    ]
  },
  "same_order_false": {
    "files": {
      "state.py": "flag=False\n",
      "leaf.py": "from state import flag as _flag\nalpha=['first']\nbeta=['second']\nif _flag:\n del alpha\n alpha=['left']\nelse:\n del alpha\n alpha=['right']\nprint('leaf',alpha)\n",
      "entry.py": "from leaf import *\nprint(alpha,beta)\n"
    },
    "order": [
      "beta",
      "alpha"
    ]
  },
  "different_order": {
    "files": {
      "state.py": "flag=True\n",
      "leaf.py": "from state import flag as _flag\nalpha=1\nbeta=2\nif _flag:\n del alpha\n alpha=3\nelse:\n del beta\n beta=4\n",
      "entry.py": "from leaf import *\nprint(alpha,beta)\n"
    },
    "order": [
      "beta",
      "alpha"
    ]
  },
  "cold_retry": {
    "files": {
      "journal.py": "n=0\n",
      "leaf.py": "import journal as _journal\n_journal.n=_journal.n+1\nalpha=['old']\nbeta=['stable']\ndel alpha\nprint('attempt',_journal.n)\ndef _attempt():\n if _journal.n==1: raise ValueError('retry')\n_attempt()\nalpha=['again']\n",
      "reader.py": "from leaf import *\n",
      "entry.py": "import journal,sys\ntry: import reader\nexcept ValueError: print('failed',journal.n,'leaf' in sys.modules,'reader' in sys.modules)\nimport reader,leaf\nprint('retry',journal.n,reader.alpha,reader.beta,reader.alpha is leaf.alpha)\n"
    },
    "order": [
      "beta",
      "alpha"
    ]
  },
  "warm_two_readers": {
    "files": {
      "leaf.py": "alpha=['first']\nbeta=['stable']\ndel alpha\nalpha=['again']\nprint('source loaded')\n",
      "left.py": "from leaf import *\n",
      "right.py": "from leaf import *\n",
      "entry.py": "import left,leaf,sys\nsaved=leaf\nold=left.alpha\nleaf.alpha=['warm']\nimport right\nprint(old,left.alpha,right.alpha,right.beta,old is left.alpha,right.alpha is leaf.alpha,sys.modules['leaf'] is saved)\n"
    },
    "order": [
      "beta",
      "alpha"
    ]
  },
  "external_public_delete": {
    "files": {
      "leaf.py": "alpha=1\nbeta=2\ndel alpha\nalpha=3\n",
      "left.py": "from leaf import *\n",
      "right.py": "from leaf import *\n",
      "entry.py": "import leaf,left\ndel leaf.alpha\nimport right\nprint(left.alpha,right.beta,hasattr(right,'alpha'))\n"
    },
    "order": [
      "beta"
    ]
  },
  "callable_static_guard": {
    "files": {
      "origin.py": "def public(): return 'old'\n",
      "leaf.py": "from origin import public as key\nsaved=key\ndel key\nkey=7\n",
      "entry.py": "from leaf import *\nprint(saved(),key)\n"
    },
    "order": [
      "saved",
      "key"
    ]
  },
  "absent_delete": {
    "files": {
      "leaf.py": "alpha=1\nprint('prefix',alpha)\ndel missing\nbeta=2\n",
      "reader.py": "from leaf import *\n",
      "entry.py": "import sys\ntry: import reader\nexcept NameError: print('missing','leaf' in sys.modules,'reader' in sys.modules)\n"
    },
    "order": None
  }
}

def run(args,cwd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=cwd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr

def sha(data):return hashlib.sha256(data).hexdigest()
OLD={"no_star_deleted","private_old_flow","explicit_old"}
POSITIVE={"straight_reinsert","final_delete","same_order_true","same_order_false","cold_retry","warm_two_readers","typed_multi_delete"}
STATIC={"different_order","callable_static_guard","absent_delete"}
EVIDENCE_ERRORS=[]
def actual_pe(pe,reader,w,phase,name):
    d=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)],cwd=w))
    regs,_,methods=registrations(d)
    opened=[];imports=[];removed=[];writes=[];families=[]
    for m in d["Methods"]:
        il=m["IL"]
        for i,x in enumerate(il):
            if callarg(x,"OpenDeletionFlowStar"):
                arg=il[i-1];assert arg["Op"]=="ldstr" and regs[arg["Arg"]]["init"]==m["Name"],(name,arg,m["Name"])
                opened.append(arg["Arg"])
            if callarg(x,"ImportDeletionFlowStar"):
                k,keys=array_back(il,i-1)
                args=il[k-3:k+1]
                assert [v["Op"] for v in args[:3]]==["ldstr","ldstr","ldstr"] and ldc(args[3])==0,args
                owner,source,pkg=[v["Arg"] for v in args[:3]]
                assert source=="leaf" and pkg=="" and m["Name"]==regs[owner]["init"],(owner,source,pkg,m["Name"])
                imports.append((owner,keys))
            if callarg(x,"RecordFlowStar") and m["Name"]==regs["leaf"]["init"]:
                args=il[i-2:i]
                assert [v["Op"] for v in args]==["ldstr","ldstr"] and args[0]["Arg"]=="leaf",args
                writes.append((args[1]["Arg"],x["Offset"]))
            if not callarg(x,"RecordDeletionFlowStar"):continue
            args=il[i-2:i];assert [v["Op"] for v in args]==["ldstr","ldstr"] and args[0]["Arg"]=="leaf" and m["Name"]==regs["leaf"]["init"],(name,args,m["Name"])
            key=args[1]["Arg"];store=il[i-3];assert store["Op"]=="stsfld", (name,il[i-14:i+1])
            field=store["Arg"]
            checks=[]
            for h in range(max(0,i-13),i-3):
                if callarg(il[h],"CheckModuleDelete","PyOps") or callarg(il[h],"CheckModuleDeleteValue","PyOps"):checks.append(h)
            assert checks,(name,key,il[i-16:i+1])
            h=checks[-1];check=il[h]
            assert il[h-2]["Op"]=="ldsfld" and il[h-2]["Arg"]==field and il[h-1]["Op"]=="ldstr" and il[h-1]["Arg"]==key,(name,key,il[h-4:i+1])
            middle=il[h+1:i-3]
            if callarg(check,"CheckModuleDeleteValue","PyOps"):
                assert middle and callarg(middle[0],"Unbound","PyErrors"),(name,key,middle)
                if len(middle)>1:
                    assert len(middle)==3 and local_index(middle[1],"stloc")==local_index(middle[2],"ldloc"),(name,key,middle)
                family="sentinel"
            else:
                assert len(middle)==1 and ldc(middle[0])==0,(name,key,middle)
                family="bound-flag"
            getter=methods[regs["leaf"]["getter"]]["IL"]
            assert any(v["Op"]=="ldsfld" and v["Arg"]==field for v in getter),(name,key,field)
            families.append(family);removed.append((key,check["Offset"],store["Offset"],x["Offset"],field,family))
    print("ACTUAL_DELETION_PE",name,phase,d["Sha256"],"opens",opened,"imports",imports,"writes",writes,"removals",removed,flush=True)
    if name in OLD:
        assert not opened and not removed and not imports,(name,opened,removed,imports)
        return
    if name in STATIC:raise AssertionError(("forbidden graph unexpectedly emitted PE",name))
    if name in POSITIVE or name=="external_public_delete":
        tree=ast.parse(CASES[name]["files"]["leaf.py"])
        delete_keys=[];stores=[]
        def collect(body):
            for stmt in body:
                if isinstance(stmt,ast.Delete):
                    delete_keys.extend(t.id for t in stmt.targets if isinstance(t,ast.Name) and not t.id.startswith("_"))
                elif isinstance(stmt,ast.Assign):
                    stores.extend(t.id for t in stmt.targets if isinstance(t,ast.Name) and not t.id.startswith("_"))
                elif isinstance(stmt,ast.If):collect(stmt.body);collect(stmt.orelse)
        collect(tree.body)
        wanted=CASES[name]["order"] if name!="external_public_delete" else ["beta","alpha"]
        assert opened==["leaf"] and imports and all(keys==wanted for _,keys in imports),(name,opened,imports,wanted)
        assert Counter(x[0] for x in removed)==Counter(delete_keys) and Counter(x[0] for x in writes)==Counter(stores),(name,removed,writes,delete_keys,stores)
        assert len(imports)==(2 if name in {"warm_two_readers","external_public_delete"} else 1)
        print("AUTHENTICATED_CHECK_CLEAR_REMOVE_REINSERT",phase,name,families,wanted,flush=True)
def audit(pe,reader,w,phase,name):
    try:actual_pe(pe,reader,w,phase,name)
    except Exception:
        traceback.print_exc();EVIDENCE_ERRORS.append((name,phase))
def main():
    cli,cp39,cp312,reader=map(lambda p:Path(p).resolve(),sys.argv[1:])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    summary={}
    for name,c in CASES.items():
        with tempfile.TemporaryDirectory(prefix="ryu-publication-delete-") as temp:
            w=Path(temp);src=w/"src";src.mkdir()
            for f,s in c["files"].items():(src/f).write_text(s,encoding="utf-8")
            entry=src/"entry.py"
            cp=[run([x,"-BS",entry],w) for x in (cp39,cp312)]
            print("CP_RAW",name,cp,{f:sha((src/f).read_bytes()) for f in c["files"]},flush=True)
            assert cp[0]==cp[1] and cp[0][0]==0 and cp[0][2]==b"",name
            code="import sys,runpy,json; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2]); m=sys.modules.get('leaf'); print('CP_ONLY_ORDER',json.dumps(None if m is None else [k for k in m.__dict__ if not k.startswith('_')]))"
            ordered=[run([x,"-BS","-c",code,src,entry],w) for x in (cp39,cp312)]
            assert ordered[0]==ordered[1] and ordered[0][0]==0 and ordered[0][2]==b"",name
            suffix=ordered[0][1][len(cp[0][1]):];assert ordered[0][1].startswith(cp[0][1]) and suffix.startswith(b"CP_ONLY_ORDER "),ordered
            actual=json.loads(suffix.split(maxsplit=1)[1])
            assert actual==c["order"],(name,actual,c["order"])
            print("CP_ONLY_NAMESPACE_ORDER",name,actual,flush=True)
            jit=run([cli,"--native","run",entry],w);print("NATIVE_JIT_RAW",name,jit,flush=True)
            jitpe=src/"__pycache__/entry/internal/entry.dll"
            jit_has_pe=jitpe.is_file()
            if jit_has_pe:audit(jitpe,reader,w,"JIT",name)
            else:print("NO_JIT_PE",name,flush=True)
            out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w)
            print("BUILD_RAW",name,built,flush=True)
            if built[0]==0:
                assert list(out.rglob("*.ilc.rsp")),name
                pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
                audit(pe,reader,w,"ILC",name)
                dist=out/"entry.dist"
                assert not [v for v in dist.rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower() or v.name=="cpython-provider.json")]
                folder=w/"搬迁";folder.mkdir();exe=folder/"app"
                shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
                empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
                moved=run([exe],empty,env);print("MOVED_RAW",name,moved,sha(exe.read_bytes()),flush=True)
                traces=[v.read_bytes().lower() for v in w.glob("trace.*")]
                assert sum(b"transferring control:" in v for v in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
                aot="CP_EQUAL" if moved==cp[0] else "RUNTIME_DIFFERENCE"
            else:
                assert built[0]==1 and b"[E0100]" in built[2] and not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll")),(name,built)
                aot="STATIC_REFUSAL"
                print("NO_AOT_PE_OR_ILC",name,flush=True)
            j="CP_EQUAL" if jit==cp[0] else ("STATIC_REFUSAL" if not jit_has_pe and b"[E0100]" in jit[2] else "RUNTIME_DIFFERENCE")
            summary[name]=[j,aot]
    print("CANDIDATE_ACTUAL_SUMMARY",json.dumps(summary,sort_keys=True),"PE_ERRORS",EVIDENCE_ERRORS,flush=True)
    assert all(summary[n]==["CP_EQUAL","CP_EQUAL"] for n in OLD|POSITIVE),summary
    assert all(summary[n]==["STATIC_REFUSAL","STATIC_REFUSAL"] for n in STATIC),summary
    assert all(v!="CP_EQUAL" for v in summary["external_public_delete"]),summary
    assert not EVIDENCE_ERRORS,EVIDENCE_ERRORS
if __name__=="__main__":main()
