"""普通模块注解旧行为实物测量；仅记录，不授予编译/执行权限。"""
from pathlib import Path
import hashlib,os,shutil,subprocess,sys,tempfile

CASES={
"plain":{
 "probe.py":"""only: int
value: int = 3
already=4
already: str
def load_only():
    try: return only
    except NameError: return "unbound"
print("inside",list(__annotations__),__annotations__["already"] is str,load_only(),value,already)
""",
 "entry.py":"""import probe
print("outside",hasattr(probe,"only"),probe.value,probe.already,probe.__annotations__["only"] is int)
""",
},
"expression":{
 "entry.py":"""import probe
print("outside",hasattr(probe,"only"),probe.payload,probe.bad)
""",
 "probe.py":"""events=[]
def mark(label,value):
    events.append(label)
    if label=="raise": raise ValueError("annotation")
    return value

only: mark("only",str)
payload: mark("annotation",int) = mark("rhs",[1])
try:
    bad: mark("raise",int) = mark("rhs_bad",7)
except ValueError:
    print("caught",bad,events)
print("annotations",list(__annotations__),__annotations__["payload"] is int)
""",
},
"dict_replacement":{
 "entry.py":"""import probe
""",
 "probe.py":"""print("setup",__annotations__=={})
original=__annotations__
a: int
class Binder:
    def __init__(self):
        self.keys=[]
    def __setitem__(self,key,value):
        self.keys.append((key,value is str))

binder=Binder()
__annotations__=binder
b: str=7
print("replace",original, b,binder.keys,__annotations__ is binder)
del __annotations__
try:
    c: float=2.5
except NameError:
    print("deleted",c)
__annotations__=[]
try:
    d: int=8
except TypeError:
    print("bad map",d)
__annotations__={}
e: float
print("new",__annotations__["e"] is float)
""",
},
"target_evaluation":{
 "entry.py":"""import probe
""",
 "probe.py":"""events=[]
class Holder: pass
holder=Holder()
mapping={}
def mark(label,value):
    events.append(label)
    return value
def base():
    return mark("base",holder)
def container():
    return mark("container",mapping)
def index():
    return mark("index","item")

base().entry: mark("annotation_attr",int)
base().entry: mark("annotation_store",str)=mark("rhs_attr",8)
container()[index()]: mark("annotation_sub",int)
container()[index()]: mark("annotation_sub_store",int)=mark("rhs_sub",11)
print(events,holder.entry,mapping,__annotations__)
""",
},
"future":{
 "entry.py":"""from __future__ import annotations
events=[]
def annotation():
    events.append("evaluated")
    return int
missing: annotation()
present: annotation()=[1]
try:
    print(missing)
except NameError:
    print("unbound")
print(__annotations__,events,present)
""",
},
"star_order":{
 "probe.py":"""held=7
held: str
only: int
first: int=3
only=9
absent: float
""",
 "consumer.py":"""from probe import *
""",
 "entry.py":"""import probe, consumer
print(probe.__annotations__)
print([k for k in consumer.__dict__ if not k.startswith("_")],consumer.held,consumer.first,consumer.only,hasattr(consumer,"absent"))
""",
},
}
def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def main():
    cli,cp39,cp312=map(lambda p:Path(p).resolve(),sys.argv[1:])
    for cp,version in [(cp39,'3.9.25'),(cp312,'3.12.13')]:
        assert subprocess.check_output([cp,'-V']).strip()==b'Python '+version.encode()
    for name,files in CASES.items():
        with tempfile.TemporaryDirectory(prefix='ryu-annotation-frontier-') as td:
            w=Path(td);src=w/'src';src.mkdir()
            for f,v in files.items():(src/f).write_text(v)
            e=src/'entry.py';cp=[run([p,'-BS',e],src) for p in (cp39,cp312)]
            print('SOURCE_HASH',name,{p:hashlib.sha256((src/p).read_bytes()).hexdigest() for p in files},flush=True)
            print('CP39',name,cp[0],flush=True);print('CP312',name,cp[1],flush=True)
            assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
            native=run([cli,'--native','run',e],src)
            print('OLD_JIT',name,native,'equal',native==cp[0],flush=True)
            b=w/'build';build=run([cli,'--native','build',e,'--onefile','-o',b],src)
            print('OLD_BUILD',name,build[0],build[2].decode(errors='replace'),flush=True)
            if build[0]!=0:
                print('OLD_NO_PRODUCT',name,'ilc',bool(list(b.rglob('*.ilc.rsp'))),flush=True)
                continue
            assert list(b.rglob('*.ilc.rsp')),(name,build)
            pe,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
            print('ACTUAL_ILC_PE',name,hashlib.sha256(pe.read_bytes()).hexdigest(),flush=True)
            assert not [f for f in (b/'entry.dist').rglob('*') if f.is_file() and (f.suffix in ('.py','.pyc') or 'libpython' in f.name.lower())]
            folder=w/'搬迁';folder.mkdir();app=folder/'app';shutil.move(b/'entry.onefile/entry',app)
            shutil.rmtree(src);shutil.rmtree(b)
            empty=w/'empty';empty.mkdir()
            moved=run([app],empty,dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace')))
            trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
            assert sum(b'transferring control:' in p for p in trace)>=2 and not any(word in t for t in trace for word in (b'libcoreclr',b'libhostfxr',b'libpython',b'ryupy.cpython'))
            print('OLD_MOVED',name,moved,'equal',moved==cp[0],'elf',hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
