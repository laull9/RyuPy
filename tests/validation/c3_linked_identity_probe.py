"""A/B: default JIT and native Linux x64, existing explicit mode, no case-specific compiler logic."""
from pathlib import Path
import os,sys,tempfile,importlib.util,hashlib,subprocess,runpy
BASE,NEW,CP39,CP312,NEWRT,OUT=(Path(s).resolve(strict=True) for s in sys.argv[1:])
spec=importlib.util.spec_from_file_location("gate",BASE/"tests/validation/native/frozen_disjoint/aot.py")
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate);gate.STEM="entry"
rejection=b"linked method decorator requires a canonical native descriptor in the current class body"
def obs(cmd,cwd,sink,env=None):
    p=subprocess.run(cmd,cwd=cwd,env=env,timeout=1800,capture_output=True)
    for suffix,data in [("out",p.stdout),("err",p.stderr),("exit",str(p.returncode).encode())]:
        (sink.parent/(sink.name+"."+suffix)).write_bytes(data)
    return (p.returncode,p.stdout,p.stderr)
def make(files,d):
    d.mkdir()
    for name,code in files.items():
        target=d/(name+".py");target.parent.mkdir(parents=True,exist_ok=True);target.write_text(code)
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
            exe=gate.inspect(out,"onefile",b[2],runtime,{key.split("/")[0] for key in files if key!="entry"}|{"__main__"},result)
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
common={"seed":"from functools import cached_property as memo\nprint('body incoming')\nclass Origin:\n    @memo\n    def data(self): return 17\n","row":"from seed import Origin\nclass Row(Origin): pass\n","col":"from seed import Origin\nclass Column(Origin): pass\n","result":"from row import Row\nfrom col import Column\nclass Panel(Row,Column): pass\n","entry":"from result import Panel\nprint('value',Panel().data)\n"}
fake="print('local module loaded')\ndef cached_property(f):\n    print('local decorator called')\n    return property(f)\n"
expected=b"local module loaded\nbody incoming\nlocal decorator called\nvalue 17\n"
bad=[]
for name in ["functools","functools/__init__"]:
    files={**common,name:fake};case=name.split("/")[-1];base=OUT/case;base.mkdir()
    try:
        with tempfile.TemporaryDirectory() as td:
            work=Path(td)/"source";make(files,work)
            checked=[obs([py,"-IBS","-c","import sys;assert 'functools' not in sys.modules;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],work,base/n) for py,n in [(CP39,"cp39"),(CP312,"cp312")]]
            assert checked==[(0,expected,b"")]*2
            jit=obs([NEW,"--native","run",work/"entry.py"],work,base/"jit")
            print("EXISTING_JIT",case,jit==checked[0],jit[0],jit[1],jit[2][-400:],flush=True)
        native("candidate",NEW,NEWRT,files,case,checked[0],b"local module loaded\nbody incoming\n",base)
    except Exception as exc:
        bad.append(case);print("DIAGNOSTIC_RED",case,repr(exc),flush=True)
assert not bad,bad
