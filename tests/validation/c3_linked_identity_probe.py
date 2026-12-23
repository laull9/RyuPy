"""A/B: default JIT and native Linux x64, existing explicit mode, no case-specific compiler logic."""
from pathlib import Path
import os,sys,tempfile,importlib.util,hashlib,subprocess,runpy
BASE,NEW,CP39,CP312,NEWRT,OUT=(Path(s).resolve(strict=True) for s in sys.argv[1:])
spec=importlib.util.spec_from_file_location("gate",BASE/"tests/validation/native/frozen_disjoint/aot.py")
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate);gate.STEM="entry"
rejection=b"do-not-use-as-a-native-success"
def obs(cmd,cwd,sink,env=None):
    p=subprocess.run(cmd,cwd=cwd,env=env,timeout=1800,capture_output=True)
    for suffix,data in [("out",p.stdout),("err",p.stderr),("exit",str(p.returncode).encode())]:
        (sink.parent/(sink.name+"."+suffix)).write_bytes(data)
    return (p.returncode,p.stdout,p.stderr)
def make(files,d):
    d.mkdir()
    for name,code in files.items():(d/(name+".py")).write_text(code)
def verify(value,cp,expected):
    if expected is None: assert value==cp,(value,cp)
    else: assert value[0]==1 and value[1]==expected and rejection in value[2],(value,expected)
def native(label,cli,runtime,files,sample,cp,expect,base):
    result=base/label;result.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        with tempfile.TemporaryDirectory(dir=root) as st:
            work=Path(st)/"source";make(files,work)
            out=work/"out"
            b=obs([cli,"--native","build",work/"entry.py","--onefile","-o",out],work,result/"build")
            if expect=="static":
                assert b[0]==1 and b"E0100" in b[2] and "多继承C3".encode() in b[2] and not list(out.rglob("*.dll")) and not list(out.rglob("*.rsp")),(sample,b)
                print("STATIC_OLD",sample,flush=True);return
            assert b[0]==0,(label,sample,b[2][-1400:])
            exe=gate.inspect(out,"onefile",b[2],runtime,(set(files)-{"entry"})|{"__main__"},result)
            dest=root/"仅搬迁 单文件";exe.parent.rename(dest)
        assert not work.exists() and list(dest.iterdir())==[dest/"entry"]
        empty=root/"blank";empty.mkdir()
        env=dict(HOME=str(empty),TMPDIR=str(empty),PATH="",PYTHONPATH="/absent",PYTHONHOME="/absent",DOTNET_ROOT="/absent",LC_ALL="C.UTF-8")
        value=obs([dest/"entry"],empty,result/"onefile",env)
        verify(value,cp,expect)
        traces=root/"trace";traces.mkdir()
        alt=obs([dest/"entry"],empty,result/"loader-run",dict(env,LD_DEBUG="libs,files",LD_DEBUG_OUTPUT=str(traces/"loader")))
        data=b"".join(p.read_bytes() for p in traces.glob("loader.*"))
        assert alt==value and data.count(b"transferring control: ")==2 and not any(k in data.lower() for k in gate.DENY)
        (result/"loader.log").write_bytes(data)
        print("NATIVE_OWNERSHIP",label,sample,"exact" if expect is None else "explicit-owner-refusal",value[0],hashlib.sha256(value[1]).hexdigest(),flush=True)
s={"defs":"from builtins import dict as default_factory\ndef chooser(self): return self\n","origin":"from defs import default_factory as build, chooser as method\nclass Root:\n    factory=build\n    frozen=method\n    twin=frozen\n    build=23\n    local=build\n","a":"from origin import Root as Base\nclass A(Base):\n    maker=list\n","b":"from origin import Root as Base\nclass B(Base):\n    maker=tuple\n","join":"from a import A\nfrom b import B\nclass Z(ORDER): pass\n","entry":"""from join import Z
from origin import Root
from a import A
from b import B
from defs import chooser
import defs,origin
z=Z()
print('before',Root.factory is dict,z.factory is dict,z.factory() is not z.factory(),Root.local)
print('bound',Root.frozen is chooser,Root.twin is chooser,z.frozen() is z,z.twin() is z)
print('mro',z.maker is A.maker,z.maker is B.maker,z.maker([3,8]))
defs.default_factory=tuple
origin.method=None
print('frozen',z.factory is dict,z.frozen() is z)
z.factory='manual'
print('shadow',z.factory,Root.factory is dict)
del z.factory
print('again',z.factory is dict)
"""}

for order in ["A,B","B,A"]:
    files={n:v.replace("ORDER",order) for n,v in s.items()};case="forward" if order=="A,B" else "inverse";base=OUT/case;base.mkdir()
    with tempfile.TemporaryDirectory() as td:
        work=Path(td)/"source";make(files,work)
        checked=[obs([py,"-IBS","-c","import sys;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],work,base/n) for py,n in [(CP39,"cp39"),(CP312,"cp312")]]
        assert checked[0]==checked[1] and checked[0][0]==0 and checked[0][2]==b""
        wanted=b"before True True True 23\nbound True True True True\nmro "+(b"True False [3, 8]" if case=="forward" else b"False True (3, 8)")+b"\nfrozen True True\nshadow manual True\nagain True\n"
        assert checked[0][1]==wanted
        jit=obs([NEW,"--native","run",work/"entry.py"],work,base/"jit")
        print("BASELINE_JIT",case,jit==checked[0],jit[0],jit[1],jit[2][-400:],flush=True)
    native("before",NEW,NEWRT,files,case,checked[0],"static",base)
