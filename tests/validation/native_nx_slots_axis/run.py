"""Same-image nested slots activation observation, fixed frozen forwarding bank. Outside repo. -ISB CPython 3.12.13 Linux x64."""
import ast, sys, subprocess, os, json, shutil, hashlib, re, traceback, tempfile, runpy
from types import SimpleNamespace
from pathlib import Path
ROOT, ARCH, OUT = [Path(x).resolve() for x in sys.argv[1:4]]
CHECK = sys.argv[4:] == ["--oracle"]
assert CHECK or sys.argv[4:] == []
assert __debug__ and sys.version_info[:3] == (3,12,13)
sys.path.insert(0,str(ROOT / "tests"))
from fetch_projects import extract
from project_gate_contract import audit_sources, load_inputs
from run_projects_onefile import build_status, host_rid, candidate_identity, run_process, streams, verified_native
assert host_rid()=="linux-x64"
rev="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
digest=lambda b:hashlib.sha256(b).hexdigest()
assert ARCH.name=="networkx-3.3.tar.gz"
assert digest(ARCH.read_bytes())=="0c127d8b2f4865f59ae9cb8aafcd60b5c70f3241ebd66f7defad7c4ab90126c9"
assert not OUT.is_relative_to(ROOT)
OUT.mkdir()
[project]=[p for p in load_inputs(ROOT)[1] if p["id"]=="networkx"]
entry=ROOT/"tests/projects"/project["entry"]
assert digest(entry.read_bytes())=="c3f37c255021e8236cbec71132ce2b09bcc2899c7cf18e5f52a91762271eb658"
store=OUT/"inputs"
(store/"_dist").mkdir(parents=True)
shutil.copyfile(ARCH,store/"_dist"/ARCH.name)
extract(store/"_dist"/ARCH.name,store/"networkx-3.3")
files,[path]=audit_sources(ROOT,store,[project])

BANK={"schema": 1, "module": "networkx.utils.decorators", "source_sha256": "78c59c1c5a28089f8e5ad95f0c711ebd114d63c0f38a13f85c0ea676a86c9a82", "merge_offset": 27198, "compile_offset": 32597, "exec_offset": 32637, "bodies": ["def argmap_shortest_path_1(G, source, target, weight, method, *, backend, **backend_kwargs):\n \n return argmap_shortest_path_2(G, source, target, weight, method, backend = backend, **backend_kwargs)#", "def argmap_bidirectional_shortest_path_5(G, source, target, *, backend, **backend_kwargs):\n \n return argmap_bidirectional_shortest_path_6(G, source, target, backend = backend, **backend_kwargs)#"]}
OBSERVER=r"""
import sys, pathlib, hashlib, json, runpy, contextlib, io, ast
root=pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root))
owner=root/'networkx/utils/decorators.py'
entry=pathlib.Path(sys.argv[2])
data=owner.read_bytes()
assert hashlib.sha256(entry.read_bytes()).hexdigest()=='c3f37c255021e8236cbec71132ce2b09bcc2899c7cf18e5f52a91762271eb658'
def off(n):
    [e]=[e for e in ast.walk(ast.parse(data)) if isinstance(e,ast.Call) and e.lineno==n]
    return sum(map(len,data.splitlines(True)[:n-1]))+e.col_offset
bank=dict(schema=1,module='networkx.utils.decorators',source_sha256=hashlib.sha256(data).hexdigest(),merge_offset=off(763),compile_offset=off(916),exec_offset=off(917),bodies=[])
history=[]
pending={}
subjects=[]
donors=[]
origins=[]
entry_names=[]
phase='cold'
def watch(f,event,arg):
    if event=='call' and f.f_code.co_filename.startswith("<class 'networkx.utils.decorators.argmap'>"):
        entry_names.append((phase,f.f_code.co_name))
    if f.f_code.co_filename!=str(owner): return
    if f.f_code.co_qualname=='argmap._lazy_compile':
        fn=f.f_locals['func']
        if event=='call':
            pending[id(f)]=(fn,fn.__code__,fn.__dict__,fn.__globals__,fn.__defaults__,fn.__kwdefaults__)
        elif event=='return':
            old,code,d,g,defaults,kw=pending.pop(id(f))
            donor=f.f_locals['real_func']
            assert arg is fn is old is fn.__kwdefaults__['_argmap__wrapper']
            assert fn.__code__ is donor.__code__ and fn.__code__ is not code
            assert d is fn.__dict__ and g is fn.__globals__ and g is not donor.__globals__
            assert defaults is fn.__defaults__ and kw is fn.__kwdefaults__
            assert all(g[k] is v for k,v in donor.__globals__.items())
            assert fn._code==donor._code and not fn.__closure__
            target=ast.parse(fn._code).body[0].body[0].value.func.id
            assert g is sys.modules['networkx.utils.decorators'].__dict__
            callee=g[target]
            origins.append((fn.__module__,fn.__qualname__,target,type(callee).__module__,type(callee).__qualname__,callee is fn.__wrapped__,sorted(donor.__globals__)))
            subjects.append((fn,fn.__code__,fn.__dict__,fn.__kwdefaults__,fn.__defaults__,g,target,callee))
            donors.append(donor)
            history.append([fn.__name__,fn.__code__.co_name,sorted(kw),fn.__code__.co_filename])
    if f.f_code.co_qualname=='argmap.compile' and event=='return':
        source=arg._code
        assert f.f_locals['code']==source
        bank['bodies'].append(source)
out=io.StringIO()
with contextlib.redirect_stdout(out):
    sys.setprofile(watch)
    ns=runpy.run_path(str(entry),run_name='__main__')
    phase='warm'
    assert ns['nx'].shortest_path(ns['graph'],'a','c')==['a','b','c']
    sys.setprofile(None)
assert hashlib.sha256(out.getvalue().encode()).hexdigest()=='545e92bed156bbaf5ee36d9477441c7c734d03fc6f44017d5f642e878a5961b6'
assert len(history)==len(bank['bodies'])==2 and not pending
for fn,code,d,kw,defaults,g,target,callee in subjects:
    assert getattr(ns['nx'],fn.__name__) is fn
    assert fn.__code__ is code and fn.__dict__ is d and fn.__kwdefaults__ is kw and fn.__defaults__ is defaults
    assert fn.__globals__ is g and g[target] is callee
assert subjects[0][1] is not subjects[1][1]
assert subjects[0][5] is subjects[1][5] and donors[0].__globals__ is not donors[1].__globals__
assert entry_names==[(state,n) for state,seq in [('cold',['<module>',history[0][1],'<module>',history[1][1]]),('warm',[history[0][1],history[1][1]])] for n in seq]
assert all(x[3:6]==("networkx.utils.backends","_dispatchable",True) for x in origins)
import random, _random
from networkx.utils.misc import PythonRandomViaNumpyBits as cls
assert cls.__mro__ == (cls,random.Random,_random.Random,object)
assert cls.__dict__['_randbelow'] is random.Random._randbelow_with_getrandbits
assert "numpy" not in sys.modules
print(json.dumps(dict(bank=bank,origins=origins,events=entry_names,swaps=history,
    random_mro=[(k.__module__,k.__name__) for k in cls.__mro__],random_route="bits")))

"""

def save(name,data):
    (OUT/name).write_text(json.dumps(data,indent=2,ensure_ascii=False))
assert len(files["networkx==3.3"]["files"])==878
# The recorded source is data only. Never evaluate bank contents in this harness.
observed=[]
for label,python in (("cp12",sys.executable),("cp13",os.environ["NX_CP13"])):
    pyver=subprocess.check_output([python,"-ISB","-c","import sys;print(sys.version.split()[0])"],text=True).strip()
    assert pyver==("3.12.13" if label=="cp12" else "3.13.5")
    p=subprocess.run([python,"-ISB","-c",OBSERVER,path,entry],cwd=OUT,capture_output=True,timeout=90)
    (OUT/(label+".stderr")).write_bytes(p.stderr)
    assert p.returncode==0 and not p.stderr
    row=json.loads(p.stdout)
    assert row["bank"]==BANK
    observed.append(row)
    save(label+".json",row)
assert observed[0]==observed[1]
audit_sources(ROOT,store,[project])
print("CP identities, owner digest, site offsets, two cold swaps and warm reuse verified",flush=True)

misc=Path(path)/"networkx/utils/misc.py"
MISC="8321c188d6030898d85f5ab9f6a0be0ee582a299cddf84f7c0477f7a71fdf2c9"
assert digest(misc.read_bytes())==MISC
[node]=[n for n in ast.parse(misc.read_bytes()).body if isinstance(n,ast.ClassDef) and n.name=="PythonRandomViaNumpyBits"]
assert node.lineno==277 and not node.decorator_list and not node.keywords
assert [ast.unparse(base) for base in node.bases]==["random.Random"]
assert [n.name for n in node.body[1:]]==["__init__","random","getrandbits","getstate","setstate","seed"]
assert all(isinstance(n,ast.FunctionDef) and not n.decorator_list for n in node.body[1:])
decorators=Path(path)/"networkx/utils/decorators.py"
assert digest(decorators.read_bytes())==BANK["source_sha256"]
src=decorators.read_text().splitlines()
assert src[:4]==["import bz2","import collections","import gzip","import inspect"]
assert src[101:104]==['    ".gz": gzip.open,','    ".gzip": gzip.open,','    ".bz2": bz2.BZ2File,']
assert src[821].strip()=="func.__is_generator = inspect.isgeneratorfunction(f)"
rcm=Path(path)/"networkx/utils/rcm.py"
assert digest(rcm.read_bytes())=="31e3a1164bfdd402e278a26d187aa487180eeca241cf9de607cb51718097df19"
assert rcm.read_text().splitlines()[4]=="from operator import itemgetter"
heaps=Path(path)/"networkx/utils/heaps.py"
assert digest(heaps.read_bytes())=="1d466e1131df10b12a89774c04f983f5f0362a2002561a7a8846a172b8c5c583"
assert heaps.read_text().splitlines()[4]=="from heapq import heappop, heappush"
# Exact source anchors are assertions only; neither compiler selection nor runtime behavior reads these.
for outer,member,base,fields,lineno in [
    ("MinHeap","_Item",[],("key","value"),21),
    ("PairingHeap","_Node",["MinHeap._Item"],("left","next","prev","parent"),135)]:
    [o]=[x for x in ast.parse(heaps.read_bytes()).body if isinstance(x,ast.ClassDef) and x.name==outer]
    [c]=[x for x in o.body if isinstance(x,ast.ClassDef) and x.name==member]
    assert c.lineno==lineno and [ast.unparse(b) for b in c.bases]==base
    assert not c.decorator_list and not c.keywords and not c.type_params
    [decl]=[x for x in c.body if isinstance(x,ast.Assign)]
    assert [ast.unparse(t) for t in decl.targets]==["__slots__"] and ast.literal_eval(decl.value)==fields
SLOT_MARKERS=("@nested-slots:MinHeap._Item::key,value",
              "@nested-slots:PairingHeap._Node:MinHeap._Item:left,next,prev,parent")
SLOT_ORACLE=r"""import sys
sys.path.insert(0,sys.argv[1])
from networkx.utils.heaps import MinHeap,PairingHeap
a=MinHeap._Item
b=PairingHeap._Node
x=b("k",17)
print(a.__qualname__,b.__qualname__,b.__base__ is a)
print(a.__slots__,b.__slots__)
print(x.key,x.value,x.left,x.next,x.prev,x.parent,hasattr(x,"__dict__"))
print(b.__init__.__closure__[0].cell_contents is b)
try:
    x.unknown=1
except AttributeError:
    print("no extras")
del x.key
print(hasattr(x,"key"))
x.key="new"
print(x.key)
"""
SLOT_EXPECTED="""MinHeap._Item PairingHeap._Node True
('key', 'value') ('left', 'next', 'prev', 'parent')
k 17 None None None None False
True
no extras
False
new
"""
for label,python in (("cp12",sys.executable),("cp13",os.environ["NX_CP13"])):
    p=subprocess.run([python,"-ISB","-c",SLOT_ORACLE,path],cwd=OUT,capture_output=True,timeout=90)
    (OUT/(label+".slots.stdout")).write_bytes(p.stdout)
    (OUT/(label+".slots.stderr")).write_bytes(p.stderr)
    assert p.returncode==0 and not p.stderr and p.stdout==SLOT_EXPECTED.encode(),(label,p)
# Independent CP-only observations, never part of the native execution decision or frozen plan.
HEAP_ORACLE=r"""import json, sys, runpy, contextlib, io, hashlib
from pathlib import Path
root=Path(sys.argv[1]).resolve()
entry=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(root))
calls=[]
def observe(f,e,arg):
    if e!='c_call' or getattr(arg,'__module__',None)!='_heapq':return
    path=Path(f.f_code.co_filename).resolve()
    if path.is_relative_to(root):
        calls.append([str(path.relative_to(root)),f.f_lineno,arg.__name__])
buf=io.StringIO()
with contextlib.redirect_stdout(buf):
    sys.setprofile(observe)
    g=runpy.run_path(str(entry),run_name='__main__')
    assert g['nx'].shortest_path(g['graph'],'a','c')==['a','b','c']
    sys.setprofile(None)
sample=calls[:]
assert hashlib.sha256(buf.getvalue().encode()).hexdigest()=='545e92bed156bbaf5ee36d9477441c7c734d03fc6f44017d5f642e878a5961b6'
from networkx.utils.heaps import BinaryHeap
from networkx.algorithms.dag import lexicographical_topological_sort
h=BinaryHeap()
calls.clear()
sys.setprofile(observe)
status=[h.insert('b',5),h.insert('a',5),h.insert('c',7),h.insert('c',1),h.insert('a',8,allow_increase=True)]
pops=[h.min(),h.pop(),h.pop(),h.min(),h.pop()]
try:h.pop()
except g['nx'].NetworkXError as err:empty=str(err)
sys.setprofile(None)
binary=calls[:]
graph=g['nx'].DiGraph()
graph.add_edges_from([('compile','test'),('lint','test'),('test','publish'),('test','docs')])
calls.clear()
sys.setprofile(observe)
order=list(lexicographical_topological_sort(graph))
sys.setprofile(None)
print(json.dumps(dict(sample=sample,flags=status,binary=binary,pops=pops,empty=empty,dag=calls,order=order),separators=(',',':')))
"""
EXPECTED_HEAP="{\"sample\":[],\"flags\":[true,true,true,true,false],\"binary\":[[\"networkx/utils/heaps.py\",339,\"heappush\"],[\"networkx/utils/heaps.py\",339,\"heappush\"],[\"networkx/utils/heaps.py\",339,\"heappush\"],[\"networkx/utils/heaps.py\",334,\"heappush\"],[\"networkx/utils/heaps.py\",334,\"heappush\"],[\"networkx/utils/heaps.py\",315,\"heappop\"],[\"networkx/utils/heaps.py\",315,\"heappop\"],[\"networkx/utils/heaps.py\",302,\"heappop\"],[\"networkx/utils/heaps.py\",302,\"heappop\"],[\"networkx/utils/heaps.py\",315,\"heappop\"]],\"pops\":[[\"c\",1],[\"c\",1],[\"b\",5],[\"a\",8],[\"a\",8]],\"empty\":\"heap is empty\",\"dag\":[[\"networkx/algorithms/dag.py\",427,\"heapify\"],[\"networkx/algorithms/dag.py\",430,\"heappop\"],[\"networkx/algorithms/dag.py\",430,\"heappop\"],[\"networkx/algorithms/dag.py\",441,\"heappush\"],[\"networkx/algorithms/dag.py\",430,\"heappop\"],[\"networkx/algorithms/dag.py\",441,\"heappush\"],[\"networkx/algorithms/dag.py\",441,\"heappush\"],[\"networkx/algorithms/dag.py\",430,\"heappop\"],[\"networkx/algorithms/dag.py\",430,\"heappop\"]],\"order\":[\"compile\",\"lint\",\"test\",\"docs\",\"publish\"]}\n"
for label,python in (("cp12",sys.executable),("cp13",os.environ["NX_CP13"])):
    try:
        p=subprocess.run([python,"-ISB","-c",HEAP_ORACLE,path,entry],cwd=OUT,capture_output=True,timeout=90)
        (OUT/(label+".heap-oracle.stdout")).write_bytes(p.stdout)
        (OUT/(label+".heap-oracle.stderr")).write_bytes(p.stderr)
        save(label+".heap-oracle.json",dict(cpython_only=True,exit=p.returncode,
             matched=p.returncode==0 and not p.stderr and p.stdout==EXPECTED_HEAP.encode(),sha256=digest(p.stdout)))
    except Exception as exc:
        save(label+".heap-oracle.json",dict(cpython_only=True,matched=False,error=str(exc)))
audit_sources(ROOT,store,[project])
if CHECK: sys.exit(0)
assert Path.cwd()==ROOT
REV=rev
FEATURE="native-linked-diamond,native-dataclass-templates,native-forward,native-module-subclass,native-uuid-values,native-random-layout,native-bzip-file,native-generator-kind,native-item-getter,native-heap-ops,native-lexical-slots"
RANDOM="RYUPY_TEST_RANDOM_LAYOUT"
UUID_FLAG="RYUPY_TEST_UUID_VALUES"
BZIP="RYUPY_TEST_BZIP_FILE"
KIND="RYUPY_TEST_GENERATOR_KIND"
ITEM="RYUPY_TEST_ITEM_GETTER"
HEAP="RYUPY_TEST_HEAP_OPS"
SLOT="RYUPY_TEST_LEXICAL_SLOTS"
for key in [SLOT,HEAP,ITEM,KIND,BZIP,UUID_FLAG,RANDOM,"RYUPY_RUNTIME_DIR","RYUPY_TEST_CIL_ENTRIES"]:
    assert key not in os.environ
variant="same-image nested slots OFF/ON (UUID, Random, host bz2, generator predicate, itemgetter, heapq active)"
signed=Path(os.environ["RANDOM_OVERLAY"])
assert digest(signed.read_bytes())=="a85a913ae6245bd8c272111fe7f31e0b154636a38f2a9c6eedeb118369b9b20e"
# Reuse only the already qualified exact scratch transform. No cross-run cache, model or prepared runtime.
overlay=runpy.run_path(str(signed))
git,sha,check_source,BEFORE,AFTER=[overlay[k] for k in ("git","sha","check_source","BEFORE","AFTER")]
bz_script=Path(os.environ["BZIP_OVERLAY"])
assert sha(bz_script)=="bda4534ed6b94dd61c2ab9d6158a6e0f08bcaec24cc53759d905e841be591ab1"
bz=runpy.run_path(str(bz_script))
kind_script=Path(os.environ["KIND_OVERLAY"])
assert sha(kind_script)=="39449cc3d2d11dddb157f2244ad0ea277cd0cb345f8a19b9c767297670688e03"
kind=runpy.run_path(str(kind_script))
item_script=Path(os.environ["ITEM_OVERLAY"])
assert sha(item_script)=="79d3eb0506607b5f0e31672cc347fed89123db8cbc5ec5c1507cdaca51731316"
item=runpy.run_path(str(item_script))
heap_script=Path(os.environ["HEAP_OVERLAY"])
assert sha(heap_script)=="d576c8f7b75cf085fedb199bd21ccff22e362afe823e1f35dbfc7b977bdcb330"
heap=runpy.run_path(str(heap_script))
LIB=bz["LIB"]
HOST=dict(path=str(LIB),resolved=str(LIB.resolve(strict=True)),sha256=sha(LIB),
          package=subprocess.check_output(["dpkg-query","-W","libbz2-1.0"],text=True).strip())
assert "1.0.8" in HOST["package"]
# Only Cargo/csproj feature wiring overlaps. All four validated family implementations remain byte-for-byte.
COMMON={"crates/ryupy-cli/Cargo.toml":"1a239758a1d351b246a3313709fb571f1c98561ec08031788fa6d197b3a0b5ea","crates/ryupy-driver/Cargo.toml":"3ac4a23c880790e4741329030fc7d277b7cc542a94dfc564178d2f14215bf765","crates/ryupy-driver/runtime_bundle_build.rs":"331ebcae63c2618c4267d8e8c1c789c3fbab0f8229bd148514fd434bd358476c","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"2892a97f369cb9b2b5e9c93eda893f11851419c1c9792af374f7c1e389eac853"}
assert set(BEFORE)&set(bz["BEFORE"])==set(COMMON)
assert all(BEFORE[p]==bz["BEFORE"][p] for p in COMMON)
BEFORE={**BEFORE,**bz["BEFORE"]}
BZ_AFTER={**AFTER,**bz["AFTER"],**COMMON}
assert len(BEFORE)==12 and len(BZ_AFTER)==14
COMBINED={"crates/ryupy-cli/Cargo.toml":"281099447323c3149b3700e9ca4a5326b9a8cfd354ef37e2a856f829529894dc","crates/ryupy-driver/Cargo.toml":"ce4359b5c340dfa59a8dcaff12dbb681a5ffb4f42a7e4ace298e295097f06f4a","crates/ryupy-driver/runtime_bundle_build.rs":"de59096ef97a9a493661064a33aa9010df83943f2dab16cd5aa151a8f0d3837d","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"c28470e7aad7e7d17df37e81a66f13743bdebffedb74e9ae5a83a53254b47340"}
assert set(BEFORE)&set(kind["BEFORE"])==set(COMBINED)==set(COMMON)
assert all(BEFORE[p]==kind["BEFORE"][p] for p in COMMON)
BEFORE={**BEFORE,**kind["BEFORE"]}
AFTER={**BZ_AFTER,**kind["AFTER"],**COMBINED}
assert len(BEFORE)==17 and len(AFTER)==20
KIND_AFTER=AFTER
WIRING={"crates/ryupy-cli/Cargo.toml":"162f6ef02998079bd07b3b91f4203a439522bda2d0a7188234a9a72dcc6fb7c9","crates/ryupy-driver/Cargo.toml":"45c4860b383aa64f52b8ae29b880e1fffdf8427c8b6e8bcfbeb60c761479ba60","crates/ryupy-driver/runtime_bundle_build.rs":"1872f5a0e5771ee708c7439e9319c4f5682b524c4d41441b450ee8c07c1bd13e","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"d0b2133cf3e50fa030d4552e6ae3d4e91e71061f904a348e4fc6bf3ea195b24e"}
assert set(BEFORE)&set(item["BEFORE"])==set(WIRING)==set(COMMON)
assert all(BEFORE[p]==item["BEFORE"][p] for p in COMMON)
BEFORE={**BEFORE,**item["BEFORE"]}
AFTER={**KIND_AFTER,**item["AFTER"],**WIRING}
assert len(BEFORE)==19 and len(AFTER)==23
ITEM_AFTER=AFTER
# The fifth overlay also shares PyNativeModules.cs registration with BZIP.
SHARED={"crates/ryupy-cli/Cargo.toml":"2c0c86016958f0acbc9d64da66da4d619f5262bda548647945e8cd539d100495","crates/ryupy-driver/Cargo.toml":"f1775f4bc25c8c74c262733fd2461774d46d9cdb7637123b7b87940d4772b544","crates/ryupy-driver/runtime_bundle_build.rs":"9eab0a2434a428c457330d70a4761bbedf1735941757fe4fb6784558ef8146d7","runtime/RyuPy.Runtime/PyNativeModules.cs":"1475770802323f419d5a7a02c21e2d2e3fb58cf87c56840795375d7778ec1788","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"6bd36eca79f7306dfd044edf66e8c187f269009b77e7b5fbe82a980314da4c9c"}
assert set(BEFORE)&set(heap["BEFORE"])==set(SHARED)==set(COMMON)|{"runtime/RyuPy.Runtime/PyNativeModules.cs"}
assert all(BEFORE[p]==heap["BEFORE"][p] for p in SHARED)
BEFORE={**BEFORE,**heap["BEFORE"]}
AFTER={**ITEM_AFTER,**heap["AFTER"],**SHARED}
assert len(BEFORE)==19 and len(AFTER)==24
slot_script=Path(os.environ["SLOT_OVERLAY"])
assert sha(slot_script)=="79bf3d836822b19ea6803bc94833778a799ac53e88102b9ffdde1e4f95d0b1d0"
slots=runpy.run_path(str(slot_script))
HEAP_AFTER=AFTER
SLOT_WIRING={"crates/ryupy-cli/Cargo.toml":"e299cb36c420e5b806f358065f352c8a89b55acdef85bc804c7f9c8aa9ede6de","crates/ryupy-driver/Cargo.toml":"dbd91a0d485959f0b1069d309d9a78ae5757e431f2c3e08faad3077333ef7cae","crates/ryupy-driver/runtime_bundle_build.rs":"466e791aa019804c2ea13c122ce146554da456970fe6f8a359ac7cc0577b4a87","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"926989c820fed4d526bbd438136f90ab5025fbe4795f32b6ac7c4ac9f94c2abb"}
assert set(BEFORE)&set(slots["BEFORE"])==set(SLOT_WIRING)==set(COMMON)
assert all(BEFORE[p]==slots["BEFORE"][p] for p in SLOT_WIRING)
BEFORE={**BEFORE,**slots["BEFORE"]}
AFTER={**HEAP_AFTER,**slots["AFTER"],**SLOT_WIRING}
assert len(BEFORE)==24 and len(AFTER)==30
assert git("rev-parse","HEAD")==rev and not git("status","--porcelain")
assert subprocess.check_output(["dotnet","--version"],text=True).strip()=="10.0.403"
assert subprocess.check_output(["rustc","--version"],text=True).startswith("rustc 1.99.1 ")
report=dict(variant=variant,base=rev,carrier=os.environ["GITHUB_SHA"],tree=git("rev-parse","HEAD^{tree}"),
            overlay=sha(signed),bz2_overlay=sha(bz_script),host=HOST,runtime_changes=AFTER,
            generator_overlay=sha(kind_script),itemgetter_overlay=sha(item_script),gate=sha(__file__),rcm=sha(rcm),
            heap_overlay=sha(heap_script),heaps=sha(heaps),
            slot_overlay=sha(slot_script),prior_slots={"run":49241133943,"artifact":16729856367,"zip":"f4d3d690c2c9c7456b3bd05f029694a1e55499e4ba53a2fea5856a8117f3d30f"},
            prior_heap={"run":49237968279,"artifact":16728058490,"zip":"e9c2050bf8544ad07415c3558cf5ac12c6adcf38d518fd6b619f66e47ebbf7eb"},
            prior_item={"run":49235200597,"artifact":16726223088,"zip":"ae37d6ec4c7c5a19def306a17995079fc2f8017e4faca6b2041a78230566aea9"},
            prior_generator={"run":49232690064,"artifact":16725852310,"zip":"e3abdc2a1e006384ebf2e9fe92e78fd8fe51fde8b48c6e4e14dcccf4c12ab194"},
            prior_stream={"run":49229722264,"artifact":16725070609,"zip":"cebe5173284c7c079a5d89c5d46b02e6e0c6b3ab5f838750001abd1fa65f59d9"},
            prior_nx={"run":49239084781,"artifact":16728384229,"zip":"9df6f3ea2f3ceb646ae2f760bdd2c7bb3e055ea4a2b6ffb8675cc166789fabb1"},sample=sha(entry),misc=MISC,
            prior_random={"run":49225849732,"artifact":16723058151,"zip":"c3d97eb2f549ca9437c817be895cd58b34cd3f8587f85202158b6e2c093eb429"},
            prior_uuid={"run":49222909469,"artifact":16722175976,"zip":"a3ac4edae03fa86188332aae4c3a79e9a0962652f8365604ba702d8a66aa878d"},
            complete=False,arms={})
save("summary.json",report)
check_source(BEFORE)
overlay["apply"]()
check_source(overlay["AFTER"])
bz["apply"]()
check_source(BZ_AFTER)
kind["apply"]()
check_source(KIND_AFTER)
item["apply"]()
check_source(ITEM_AFTER)
heap["apply"]()
check_source(HEAP_AFTER)
slots["apply"]()
shutil.copyfile("runtime/RyuPy.Runtime/PyNestedSlotProof.cs",OUT/"PyNestedSlotProof.cs")
shutil.copyfile("runtime/RyuPy.Runtime/PyHeapOps.cs",OUT/"PyHeapOps.cs")
shutil.copyfile("runtime/RyuPy.Runtime/PyItemGetter.cs",OUT/"PyItemGetter.cs")
shutil.copyfile("runtime/RyuPy.Runtime/PyNativeGeneratorKind.cs",OUT/"PyNativeGeneratorKind.cs")
check_source(AFTER)
shutil.copyfile("runtime/RyuPy.Runtime/PyBzipFile.cs",OUT/"PyBzipFile.cs")
(OUT/"overlay.diff").write_bytes(subprocess.check_output(["git","diff","--no-ext-diff"]))
shutil.copyfile("runtime/RyuPy.Runtime/PyRandomLayout.cs",OUT/"PyRandomLayout.cs")
def bundle():
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    assert not target.exists()
    cargo=["cargo","build","--locked","-p","ryupy-cli","--features",FEATURE,"--message-format=json-render-diagnostics"]
    report["cargo"]=cargo
    save("summary.json",report)
    log=OUT/"cargo.jsonl"
    with log.open("wb") as stream:
        subprocess.run(cargo,stdout=stream,check=True,timeout=1800)
    rows=[json.loads(x) for x in log.read_text().splitlines()]
    assert rows[-1]["reason"]=="build-finished" and rows[-1]["success"]
    [clirow]=[r for r in rows if r.get("executable") and r["target"]["name"]=="ryupy"]
    cli=Path(clirow["executable"]).resolve(strict=True)
    assert cli==target/"debug/ryupy"
    [driver]=[r for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]=="ryupy_driver"]
    for key,row in [("cli",clirow),("driver",driver)]:
        report[key+"_features"]=row["features"]
        assert set(row["features"])==set(FEATURE.split(","))|({"native-abc-views"} if key=="driver" else set()),row["features"]
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/payload.name)
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"NestedSlotPlan\x00" in blob
    assert b"PyHeapOps\x00" in blob
    assert b"PyItemGetter\x00" in blob
    assert b"PyNativeGeneratorKind\x00" in blob and b"PyBzipFile\x00" in blob
    assert b"FinalizeRandom\x00" in blob and b"CilEntryProbe\x00" in blob
    assert b"FinalizeModuleLayout\x00" in blob and b"PyUuid\x00" in blob
    for key,expected in {"ryupy_mir":{"native-generator-kind","native-abc-views","native-dataclass-templates","native-forward"},
                         "ryupy_hir":{"native-dataclass-templates","native-forward","native-lexical-slots"}}.items():
        [actual]=[r["features"] for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]==key]
        assert set(actual)==expected,actual
        report[key+"_features"]=actual
    assert blob in cli.read_bytes()
    report.update(runtime_sha256=digest(blob),runtime_payload_sha256=sha(payload),cli_sha256=sha(cli),cargo_log_sha256=sha(log))
    check_source(AFTER)
    assert git("rev-parse","HEAD")==REV
    assert set(git("diff","--name-only").splitlines())==set(BEFORE)
    assert set(git("ls-files","--others","--exclude-standard").splitlines())==set(AFTER)-set(BEFORE)
    save("summary.json",report)


bundle()
env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT",
        "MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
# Recheck the exact same ordinary-user fixture under the combined compiler and activations.
with tempfile.TemporaryDirectory(prefix="random-body-") as wd:
    body=Path(wd)/"entry.py"
    body.write_text(overlay["SOURCE"]["entry"])
    assert sha(body)=="444e4e8a9f15e68bbf4a5701775fe11b9939fc2d82a07077479d9cae2d21843d"
    proof=OUT/"user.jsonl"
    active={**env,SLOT:"1",HEAP:"1",ITEM:"1",KIND:"1",BZIP:"1",RANDOM:"1",UUID_FLAG:"1","RYUPY_TEST_CIL_ENTRIES":str(proof)}
    run_process([cli,"--native","run",body],body.parent,active,OUT/"user",180,OUT)
    assert streams(OUT,"user")== (overlay["EXPECTED"]["entry"].encode(),b"")
    assert sha(body.parent/"__pycache__/entry/internal/RyuPy.Runtime.dll")==report["runtime_sha256"]
    report["user_calls"]=overlay["verify_calls"](overlay["entries"](proof))
    save("summary.json",report)
GUARD="NotImplementedError: lexical class factory does not support class protocol __slots__"
def ilc_witness(build,log,main,evidence,source_sha=BANK['source_sha256']):
    [pe]=[Path(line.partition("：")[2]) for line in log.splitlines() if line.startswith("CIL 中间产物：")]
    assert pe.name==main.stem+".dll" and pe.resolve(strict=True).is_relative_to(build)
    staged=pe.parent/"RyuPy.Runtime.dll"
    assert digest(staged.read_bytes())==report["runtime_sha256"]
    [rsp]=[p for p in build.rglob("*.ilc.rsp") if p.name.startswith("RyuPyAotHost_")]
    [host]=[p for p in rsp.parents if p.is_relative_to(build) and (p/"Host.csproj").is_file()]
    assert subprocess.check_output(["dotnet","--version"],cwd=host,text=True,env=env).strip()=="10.0.403"
    if (host/"sdk.version").exists():
        assert (host/"sdk.version").read_text(encoding="utf-8-sig").strip()=="10.0.403"
    shutil.copyfile(rsp,evidence/"actual.ilc.rsp")
    inputs={}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg=line.strip()
        if not arg.startswith("-r:"):
            continue
        item=Path(arg[3:].strip('"'))
        if item.name not in (pe.name,staged.name):
            continue
        assert item.name not in inputs
        actual=host/item
        assert actual.is_file() and not actual.is_symlink()
        sha=digest(actual.read_bytes())
        assert sha==digest((pe.parent/item.name).read_bytes())
        inputs[item.name]={"ref":str(actual),"sha256":sha}
    assert set(inputs)=={pe.name,staged.name}
    witness=dict(inputs=inputs,rsp_sha256=digest(rsp.read_bytes()),managed=digest(pe.read_bytes()),
                 runtime=report["runtime_sha256"],source_sha256=source_sha)
    data=pe.read_bytes()
    witness["proof_strings"]={p:p.encode("utf-16le") in data for p in SLOT_MARKERS}
    (evidence/"ilc.json").write_text(json.dumps(witness,indent=2))
    return witness


def provider_observation(target,evidence,exitcode,streams_ref,enabled=True):
    # Separate loader run, no CIL instrumentation. Retain the exact child feature combination.
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        binary=root/target.name
        shutil.copy2(target,binary)
        child={"HOME":folder,"TMPDIR":folder,"PATH":"","LC_ALL":"C.UTF-8",
               HEAP:"1",ITEM:"1",KIND:"1",BZIP:"1",RANDOM:"1",UUID_FLAG:"1","LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(root/"loader")}
        tag="loaded" if enabled else "loaded-off"
        if enabled: child[SLOT]="1"
        p=run_process([binary],root,child,evidence/tag,90,evidence,check=False)
        raw=b"".join(log.read_bytes() for log in root.glob("loader.*"))
        (evidence/(tag+".loader.log")).write_bytes(raw)
        assert not p["failure"] and p["exit"]==exitcode and streams(evidence,tag)==streams_ref
        assert b"transferring control:" in raw and b"libc.so" in raw
        assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
        loaded=any(("calling init: "+str(p)).encode() in raw for p in (LIB,LIB.resolve(strict=True)))
        assert sha(LIB)==HOST["sha256"]
        assert loaded, "expected host libbz2 initialization"
        return loaded


def deny_slots(target,dest,clean,receipt,evidence,warm):
    assert SLOT not in clean and clean[HEAP]=="1" and clean[ITEM]=="1" and clean[KIND]=="1" and clean[BZIP]=="1" and clean[RANDOM]=="1" and clean[UUID_FLAG]=='1' and not receipt.exists()
    sha=digest(target.read_bytes())
    result=run_process([target],dest,clean,evidence/"off",90,evidence,check=False)
    actual=streams(evidence,"off")
    assert not result["failure"] and result["exit"]==1 and not actual[0]
    expected_trace=('Traceback (most recent call last):\n'+
        ('  File "warm.py", line 1, in <module>\n' if warm else '')+
        '  File "networkx_sample.py", line 2, in <module>\n'
        '  File "__init__.py", line 19, in <module>\n'
        '  File "__init__.py", line 6, in <module>\n'
        '  File "heaps.py", line 13, in <module>\n'+GUARD+'\n').encode()
    assert actual[1]==expected_trace,actual
    receipt.rename(evidence/"off.jsonl")
    rows=[json.loads(l) for l in (evidence/"off.jsonl").read_text().splitlines()]
    expected=["__main__"]+(["networkx_sample"] if warm else [])+[
        "networkx","networkx.lazy_imports","networkx.exception","networkx.utils","networkx.utils.misc","networkx.utils.decorators","networkx.utils.random_sequence","networkx.utils.union_find","networkx.utils.rcm","networkx.utils.heaps"]
    assert [r["module"] for r in rows if r["kind"]=="module"]==expected
    assert len(rows)==len(expected)+15
    assert [(r["kind"],r["module"],r["qualname"],r["first_line"]) for r in rows if r["kind"]=="function"]==[
        ("function",BANK["module"],q,l) for q,l in (("py_random_state",316),("argmap.__init__",715),("argmap.__call__",767))]*5
    assert digest(target.read_bytes())==sha
    return dict(image=sha,modules=expected,exit=1,first="heaps.py:13 lexical slots refused",
                host_loaded=provider_observation(target,evidence,1,actual,enabled=False))

def execute(label):
    evidence=OUT/label
    evidence.mkdir()
    warm=label=="warm"
    with tempfile.TemporaryDirectory(prefix="nx-case-") as temp:
        work=Path(temp)
        source=work/"source"
        shutil.copytree(store,source)
        _,[pkg]=audit_sources(ROOT,source,[project])
        main=work/entry.name
        shutil.copyfile(entry,main)
        if warm:
            main=work/"warm.py"
            main.write_text('from networkx_sample import nx, graph\nprint(nx.shortest_path(graph, "a", "c"))\n')
        cp_env=dict(env,PYTHONPATH=pkg,PYTHONHASHSEED="0",PYTHON_COLORS="0")
        run_process([sys.executable,"-SB",main],work,cp_env,evidence/"cp",90,evidence)
        cp=streams(evidence,"cp")
        assert not cp[1]
        if warm:
            assert cp[0]==(OUT/"cold/cp.stdout").read_bytes()+b"['a', 'b', 'c']\n"
        else:
            assert digest(cp[0])=="545e92bed156bbaf5ee36d9477441c7c734d03fc6f44017d5f642e878a5961b6"
        build=work/"build"
        command=[cli,"--native"]
        if label!="control":
            bank_path=work/"forward.json"
            bank_path.write_text(json.dumps(BANK))
            command.extend(["--frozen-forward-plan",bank_path])
        command.extend(["build",main,"--onefile","-o",build,"-I",pkg])
        result=run_process(command,work,env,evidence/"build",900,evidence,check=False)
        raw,err=streams(evidence,"build")
        status,diag=build_status(result,err)
        log=err.decode(errors="replace")
        if status!="built":
            blocks=re.split(r"(?m)(?=^\[E\d{4}\] Error:)",log)
            first=next((b for b in blocks if b.startswith("[E")),log)
            return dict(status=status,detail=diag,phase="build",first=first[:1400],
                        locations=re.findall(r"networkx/[\w./]+\.py:\d+:\d+",log),
                        bank_selected=False if label=="control" else None)
        witness=ilc_witness(build,log,main,evidence)
        witness.update(entry=sha(main),sample=sha(work/entry.name))
        assert witness["sample"]==report["sample"]
        exe=verified_native(build,SimpleNamespace(name=main.stem),err,mode="onefile")
        assert exe.parent==build/(main.stem+".onefile") and list(exe.parent.iterdir())==[exe]
        dist=build/(main.stem+".dist")
        assert dist.is_dir() and not any(
            p.name.lower().startswith(("libpython","cpython-provider","ryupy.cpython"))
            or p.suffix.lower() in (".py",".pyc") or p.name=="forward.json" for p in dist.rglob("*"))
        audit_sources(ROOT,source,[project])
        with tempfile.TemporaryDirectory(prefix="冷启动 NX ") as relocated:
            dest=Path(relocated)
            target=dest/exe.name
            shutil.copy2(exe,target)
            shutil.rmtree(work)
            assert not work.exists() and list(dest.iterdir())==[target]
            receipt=evidence/"entries.jsonl"
            clean=dict(PATH="",LC_ALL="C.UTF-8",HOME=relocated,TMPDIR=relocated,
                       RYUPY_TEST_CIL_ENTRIES=str(receipt))
            clean[UUID_FLAG]="1"
            clean[RANDOM]="1"
            clean[BZIP]="1"
            clean[KIND]="1"
            clean[ITEM]="1"
            clean[HEAP]="1"
            off=deny_slots(target,dest,clean,receipt,evidence,warm)
            active=dict(clean,**{SLOT:"1"})
            assert set(active.items())-set(clean.items())=={(SLOT,"1")}
            native=run_process([target],dest,active,evidence/"native",90,evidence,check=False)
            assert digest(target.read_bytes())==off["image"]
            actual=streams(evidence,"native")
            events=[json.loads(l) for l in receipt.read_text().splitlines()] if receipt.exists() else []
            calls=[e for e in events if e["kind"]=="native-template"]
            modules=[x.get("module") for x in events if x.get("kind")=="module"]
            row=dict(off=off,modules=modules,ilc=witness,phase="moved-execution",exit=native["exit"],failure=native["failure"],
                     first_error=actual[1].decode(errors="replace")[:1500],template_calls=calls,
                     event_count=len(events),last_events=events[-6:],sha256=digest(target.read_bytes()))
            if native["failure"] or native["exit"] not in (0,1):
                return dict(row,status="native-infrastructure-error")
            lines=actual[1].decode(errors="replace").splitlines()
            row["last_exception"]=lines[-1][:500] if lines else ""
            row["last_trace_location"]=re.findall(r'File "([^"]+)", line (\d+)',"\n".join(lines))[-1:]
            row["import_failure"]=next((line for line in reversed(lines) if line.startswith(("ModuleNotFoundError:","ImportError:"))),None)
            row["decorator_import_source"]=next((src[int(n)-1] for f,n in row["last_trace_location"] if f=="decorators.py" and 0<int(n)<=len(src)),None)
            row["rcm_getter_enclosing_calls"]=[e for e in events if e.get("kind")=="function"
                and e.get("module")=="networkx.utils.rcm" and e.get("qualname") in ("connected_cuthill_mckee_ordering","pseudo_peripheral_node")]
            row["rcm_getter_sites"]="not reached" if not row["rcm_getter_enclosing_calls"] else "function entered; site execution unverified"
            row["heap_enclosing_calls"]=[e for e in events if e.get("kind")=="function"
                and ((e.get("module")=="networkx.utils.heaps" and e.get("qualname") in ("BinaryHeap.min","BinaryHeap.pop","BinaryHeap.insert"))
                or (e.get("module")=="networkx.algorithms.dag" and e.get("qualname")=="lexicographical_topological_sort"))]
            row["heap_site_calls_verified"]=False
            row["nested_methods"]=[e for e in events if e.get("kind")=="function" and e.get("module")=="networkx.utils.heaps"
                and (e.get("qualname") or "").startswith(("MinHeap._Item.","PairingHeap._Node."))]
            save(label+"/activated.json",row)
            row["host_loaded"]=provider_observation(target,evidence,native["exit"],actual)
            row["loader"]="no Python provider load observed"
            row["random_class_calls"]=[e for e in events if e.get("module")=="networkx.utils.misc" and (e.get("qualname") or "").startswith("PythonRandomViaNumpyBits.")]
            row["unknown"]=sum(e.get("kind")=="unknown" for e in events)
            if native["exit"]!=0 or cp!=actual:
                return dict(row,status="native-mismatch")
            want=[dict(kind="native-template",module=BANK["module"],function=fn,target=tgt)
                  for fn,tgt in (("argmap_shortest_path_1","argmap_shortest_path_2"),
                                 ("argmap_bidirectional_shortest_path_5","argmap_bidirectional_shortest_path_6"))]
            assert [*modules[:len(off["modules"])]]==off["modules"]
            assert all(witness["proof_strings"].values()),witness
            assert calls==want*(2 if warm else 1)
            return dict(row,status="matched-probed")

for label in ("control","cold","warm"):
    try:
        row=execute(label)
    except Exception as e:
        traceback.print_exc()
        row=dict(status="invalid-evidence",detail=str(e))
    report["arms"][label]=row
    save("summary.json",report)
    print(label,json.dumps(row,ensure_ascii=False)[:1800],flush=True)
check_source(AFTER)
assert sha(cli)==report["cli_sha256"]
audit_sources(ROOT,store,[project])
control=report["arms"]["control"]
control_ok=(control["status"]=="unsupported" and
            {"networkx/utils/decorators.py:916:20","networkx/utils/decorators.py:917:9"}<=set(control["locations"]))
matched=all(report["arms"][k]["status"]=="matched-probed" for k in ("cold","warm"))
report.update(complete=control_ok and matched,control_ok=control_ok,both_matched=matched)
save("summary.json",report)
with open(os.environ.get("GITHUB_STEP_SUMMARY",OUT/"summary.md"),"a") as md:
    print("### "+variant,file=md)
    for label,row in report["arms"].items():
        print("*",label,row["status"],row.get("last_trace_location",row.get("locations",[])[:2]),"thunks",len(row.get("template_calls",[])),file=md)
    print("Original package; scratch runtime, not product promotion. Host libbz2 required. Emitted proof or import alone is not instance or heap usage. Separate CP-only heap oracles do not count toward native results.",file=md)
sys.exit(0 if report["complete"] else 1)
