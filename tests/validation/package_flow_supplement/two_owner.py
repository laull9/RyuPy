"""Two actual independent package owners with identical source site offsets and different real values."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from package_pe import audit_package_sites,site_offset
from slot_pe import check_slot
FILES={
  "p/__init__.py": "from .initial import value as key\nsaved=key\nfrom .leaf import *\n",
  "p/initial.py": "value=['p-old']\n",
  "p/leaf.py": "key=['p-new']\nabsent:int\n",
  "q/__init__.py": "from .initial import value as key\nsaved=key\nfrom .leaf import *\n",
  "q/initial.py": "value=['q-old']\n",
  "q/leaf.py": "key=['q-new']\nabsent:int\n",
  "entry.py": "import p,q,sys\nprint(p.key,q.key,p.key is q.key,p.saved,q.saved,p.key is p.leaf.key,q.key is q.leaf.key,p.leaf is sys.modules['p.leaf'],q.leaf is sys.modules['q.leaf'])\n"
}
CP=(0,b"['p-new'] ['q-new'] False ['p-old'] ['q-old'] True True True True\n",b"")
def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()
def audit(pe,star_reader,reader,w,phase):
    status,out,err=run(["dotnet",star_reader,pe],w);assert status==0 and not err,(phase,status,err)
    rows=[line.split() for line in out.decode().splitlines()]
    status,out,err=run(["dotnet",reader,pe],w);assert status==0 and not err,(phase,status,err)
    data=json.loads(out)
    assert FILES["p/__init__.py"]==FILES["q/__init__.py"]
    site=site_offset(FILES["p/__init__.py"],"leaf",0)
    assert site==site_offset(FILES["q/__init__.py"],"leaf",0)
    regs,_,_=audit_package_sites(data,rows,[("p","leaf",0,3,["key"]),("q","leaf",0,3,["key"])],FILES,phase)
    fields=[]
    for owner in ("p","q"):
        target=owner+".initial"
        fields.append(check_slot(pe,reader,owner,"key",target,True,False,None,1,
            ("relative",target,"initial","value",["value"],[],1,["p.initial","q.initial"]),False))
    assert len(set(fields))==2 and regs["p"]["init"]!=regs["q"]["init"] and regs["p"]["getter"]!=regs["q"]["getter"],(fields,regs)
    print("ACTUAL_TWO_OWNER_SAME_SITE_DIFF_ID_FIELD",phase,site,fields,regs["p"]["init"],regs["q"]["init"],data["Sha256"],flush=True)
def main():
    cli,cp39,cp312,star_reader,reader=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    with tempfile.TemporaryDirectory(prefix="ryu-package-two-owner-") as temp:
        w=Path(temp);src=w/"src";src.mkdir()
        for f,s in FILES.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
        entry=src/"entry.py"
        print("SOURCE_HASHES",{f:sha((src/f).read_bytes()) for f in FILES},flush=True)
        native=run([cli,"--native","run",entry],w);print("JIT_RAW",native,flush=True)
        out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w);print("BUILD_RAW",built,flush=True)
        assert built[0]==0 and list(out.rglob("*.ilc.rsp")),built
        pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
        errors=[]
        for phase,path in (("JIT",src/"__pycache__/entry/internal/entry.dll"),("ILC",pe)):
            try:audit(path,star_reader,reader,w,phase)
            except Exception:traceback.print_exc();errors.append(phase)
        assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
        assert native==CP and not errors,(native,CP,errors)
        print("TWO_OWNER_PE_ONLY_RECHECK",flush=True)
if __name__=="__main__":main()
