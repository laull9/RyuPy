"""Default-native ordinary module delete/reinsert baseline; not a compatibility claim."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
CASES={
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
def actual_pe(pe,reader,w,phase):
    d=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)],cwd=w))
    calls=[]
    for m in d["Methods"]:
        for x in m["IL"]:
            if x["Op"]!="call":continue
            a=str(x["Arg"])
            if a.startswith("[RyuPy.Runtime]RyuPy.Runtime.") and (any(k in a for k in
                ("OpenFlowStar[","OpenHiddenFlowStar[","OpenAnnotationFlowStar[","RecordFlowStar[","ImportFlowStar[","ImportHiddenFlowStar[","ImportAnnotationFlowStar[","ImportStar[","Delete","RegisterSourceLocated[","RegisterInstanceSourceLocated["))):
                calls.append((m["Name"],x["Offset"],a))
    print("ACTUAL_PE",phase,d["Sha256"],calls,flush=True)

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
            if jitpe.is_file():actual_pe(jitpe,reader,w,"JIT")
            else:print("NO_JIT_PE",name,flush=True)
            out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w)
            print("BUILD_RAW",name,built,flush=True)
            if built[0]==0:
                assert list(out.rglob("*.ilc.rsp")),name
                pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
                actual_pe(pe,reader,w,"ILC")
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
            j="CP_EQUAL" if jit==cp[0] else ("STATIC_REFUSAL" if not jitpe.is_file() and b"[E0100]" in jit[2] else "RUNTIME_DIFFERENCE")
            summary[name]=[j,aot]
    print("BASELINE_NOT_NEW_COMPATIBILITY",json.dumps(summary,sort_keys=True),flush=True)
if __name__=="__main__":main()
