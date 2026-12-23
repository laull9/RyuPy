"""普通模块注解候选的物理 JIT/OneFile；旧边界仍必须明确保留。"""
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
"delete_guard":{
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
    root=Path.cwd()
    for name in ("m3_7_eager_module_annotations.py","m3_7_eager_module_annotation_mapping.py","m3_7_eager_annotated_targets.py","m3_7_future_annotations_setup.py","m3_7_future_annotations_scope.py"):
        CASES[name]={"entry.py":(root/"tests/e2e/phase3"/name).read_text()}
    CASES["plain_no_module_annotation"]={"entry.py":"""def read():
    value: int=5
    return value+2
try:
    print(__annotations__)
except NameError:
    print("no module annotation")
print(read())
"""}
    CASES["future_simple"]={"entry.py":"""from __future__ import annotations
x: int
y: str = 7
print(__annotations__,y)
try:
    print(x)
except NameError:
    print("unbound")
"""}
    # 首载体实际7项已通过，唯一产品改动是旧 pending 标记。复验实际普通模块和
    # 新转正源及尚待执行的旧future对照、无模块注解源，不重跑完全相同的其他六项。
    chosen={"plain","m3_7_eager_annotated_targets.py","m3_7_future_annotations_setup.py","m3_7_future_annotations_scope.py","plain_no_module_annotation","future_simple"}
    negative=set()
    old_future={"m3_7_future_annotations_setup.py","m3_7_future_annotations_scope.py"}
    errors=[]
    for name,files in CASES.items():
        if name not in chosen: continue
        with tempfile.TemporaryDirectory(prefix='ryu-annotation-frontier-') as td:
            w=Path(td);src=w/'src';src.mkdir()
            for f,v in files.items():(src/f).write_text(v)
            e=src/'entry.py';cp=[run([p,'-BS',e],src) for p in (cp39,cp312)]
            print('SOURCE_HASH',name,{p:hashlib.sha256((src/p).read_bytes()).hexdigest() for p in files},flush=True)
            print('CP39',name,cp[0],flush=True);print('CP312',name,cp[1],flush=True)
            oracle=cp[1]
            assert oracle[0]==0 and not oracle[2],(name,cp)
            if name in old_future:
                # CP3.9 的非简单 future 目标确实可能求值；这两条原有用例的旧产品
                # 只接受3.12目标，不把真实3.9差异记成等价。
                if name.endswith('_setup.py'):
                    assert cp[0][0]==1 and b'NameError' in cp[0][2],(name,cp)
                print('OLD_FUTURE_VERSION_SCOPE',name,'native_cp312_only',flush=True)
            else:
                assert cp[0]==oracle,(name,cp)
            native=run([cli,'--native','run',e],src)
            print('JIT',name,native,'equal',native==oracle,flush=True)
            if name in negative:
                if native[0]==0 or b'E0100' not in native[2]: errors.append((name,'jit static guard',native))
            elif native!=oracle: errors.append((name,'jit mismatch',native,oracle))
            b=w/'build';build=run([cli,'--native','build',e,'--onefile','-o',b],src)
            print('BUILD',name,build[0],build[2].decode(errors='replace'),flush=True)
            if build[0]!=0:
                ilc=bool(list(b.rglob('*.ilc.rsp')))
                print('NO_PRODUCT',name,'ilc',ilc,flush=True)
                if name not in negative or b'E0100' not in build[2] or ilc: errors.append((name,'build failed',build))
                continue
            if name in negative: errors.append((name,'unexpected build success'))
            assert list(b.rglob('*.ilc.rsp')),(name,build)
            pe,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
            print('ACTUAL_ILC_PE',name,hashlib.sha256(pe.read_bytes()).hexdigest(),flush=True)
            assert not [f for f in (b/'entry.dist').rglob('*') if f.is_file() and (f.suffix in ('.py','.pyc') or 'libpython' in f.name.lower())]
            folder=w/'搬迁';folder.mkdir();app=folder/'app';shutil.move(b/'entry.onefile/entry',app)
            data=app.read_bytes()
            assert data.startswith(b'\x7fELF'),(name,'OneFile physical format')
            shutil.rmtree(src);shutil.rmtree(b)
            empty=w/'empty';empty.mkdir()
            moved=run([app],empty,dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace')))
            trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
            assert sum(b'transferring control:' in p for p in trace)>=2 and not any(word in t for t in trace for word in (b'libcoreclr',b'libhostfxr',b'libpython',b'ryupy.cpython'))
            print('MOVED',name,moved,'equal',moved==oracle,'elf',hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
            if moved!=oracle: errors.append((name,'moved mismatch',moved,oracle))
    assert not errors,errors
if __name__=='__main__':main()
