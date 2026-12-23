"""A/B: default JIT and native Linux x64, existing explicit mode, no case-specific compiler logic."""
from pathlib import Path
import os,sys,tempfile,importlib.util,hashlib,subprocess,runpy
BASE,NEW,OLD,CP39,CP312,NEWRT,OLDRT,OUT=(Path(s).resolve(strict=True) for s in sys.argv[1:])
spec=importlib.util.spec_from_file_location("gate",BASE/"tests/validation/native/frozen_disjoint/aot.py")
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate);gate.STEM="entry"
f=runpy.run_path(str(BASE/"tests/aot/ordinary_mi/dag_controls.py"))
live=runpy.run_path(str(BASE/"tests/aot/ordinary_mi/live_root_controls.py"))
def keys(sample):
    if sample=="local":return {"nodes#Mark","nodes#End","nodes#Mid,nodes#Mark,nodes#End","nodes#Leaf,nodes#Mid"}
    if sample=="three":return {"family#Red","family#Green","family#Blue","family#Mix,family#Red,family#Green,family#Blue","family#Child,family#Mix"}
    if sample.startswith("cross"):
        pair=("left#Left,right#Right" if sample=="cross" else "right#Right,left#Left")
        return {"roots#Color","roots#Ink","left#Left,roots#Color,roots#Ink","right#Right,roots#Ink","leaf#Join,"+pair,"leaf#Child,leaf#Join"}
    if sample in ("repeat","contradict"):
        return {"nodes#A","nodes#B","nodes#X,nodes#A,nodes#B","nodes#Y,nodes#B,nodes#A",
            "bad#Bad,"+("nodes#A,nodes#A" if sample=="repeat" else "nodes#X,nodes#Y")}
    if sample.startswith("capture_"):
        return {"bases#Mark","bases#End","decoy#Mark","decoy#Other","decoy#Dummy,decoy#Mark,decoy#Other",
            "use#Pair,bases#Mark,bases#End"}
    if sample in live["CASES"]:
        a,b=("Twin","Twin") if sample=="same_spelling" else ("Row","Column")
        return {"source_root#Origin","source_left#"+a+",source_root#Origin","source_right#"+b+",source_root#Origin",
            "source_join#Join,source_left#"+a+",source_right#"+b}
    raise ValueError(sample)
def audit(pe,sample,label,result,modules):
    import json
    q=subprocess.run([CP312,"-B",BASE/"tests/validation/source_provenance/ci/read_pe_decoder.py",pe,"old","actual-source-graph"],capture_output=True,timeout=180)
    assert q.returncode==0,(sample,q.stderr[-500:])
    m=json.loads(q.stdout);assert m["sha256"]==hashlib.sha256(pe.read_bytes()).hexdigest()
    methods={f["token"]:f for f in m["methods"]};[cold]=[f for f in methods.values() if f["method"]["name"]=="__init_functions"]
    ins=cold["body"]["instructions"];signed=[];registered=set();seen=set()
    for i,node in enumerate(ins):
        ref=node.get("target",{})
        if node["opcode"]!="0x28" or ref.get("owner")!="RyuPy.Runtime.PyModules" or ref.get("name")!="RegisterSourceLocated":continue
        first=ins[i-16];fp=ins[i-8];ctor=ins[i-7];assert first["opcode"]=="0x72" and fp["opcode"]=="0xfe06" and ctor["target"]["owner"]=="RyuPy.Runtime.PyModuleInit"
        name=first["string"];assert name not in registered;registered.add(name)
        entry=methods[fp["token"]];body=entry["body"]["instructions"]
        for j,op in enumerate(body):
            rr=op.get("target",{})
            if rr.get("owner")!="RyuPy.Runtime.PyOps" or rr.get("name")!="PrepareSiblingClass":continue
            assert op["opcode"]=="0x28" and body[j-1]["opcode"]=="0x72";proof=body[j-1]["string"]
            assert proof.startswith("@linked:@live:"+name+"#"),(name,proof)
            signed.append(proof[len("@linked:@live:"):]);seen.add((entry["token"],j))
    count=sum(1 for f in methods.values() for op in (f.get("body") or {}).get("instructions",[]) if op.get("target",{}).get("owner")=="RyuPy.Runtime.PyOps" and op["target"].get("name")=="PrepareSiblingClass")
    assert len(seen)==count==len(signed) and set(signed)==keys(sample) and len(signed)==len(set(signed)) and registered==modules,(sample,registered,modules,signed,keys(sample))
    (result/"actual-class-edges.json").write_text(json.dumps({"modules":sorted(registered),"ordered_edges":signed},indent=2))
def obs(cmd,cwd,sink,env=None):
    p=subprocess.run(cmd,cwd=cwd,env=env,timeout=1800,capture_output=True)
    for suffix,data in [("out",p.stdout),("err",p.stderr),("exit",str(p.returncode).encode())]:
        (sink.parent/(sink.name+"."+suffix)).write_bytes(data)
    return (p.returncode,p.stdout,p.stderr)
def make(files,d):
    d.mkdir()
    for name,code in files.items():(d/(name+".py")).write_text(code)
def verify(value,cp,expected):
    if isinstance(expected,bytes):
        assert value[0]==1 and value[1]==expected and b"linked diamond requires exact committed classes from current compiled module executions" in value[2],(value,expected)
    else: assert expected is None and value==cp,(value,cp,expected)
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
                print("STATIC_NO_EMISSION",sample,flush=True);return
            assert b[0]==0,(label,sample,b[2][-1400:])
            exe=gate.inspect(out,"onefile",b[2],runtime,(set(files)-{"entry"})|{"__main__"},result)
            pe,=(out/"entry.build").glob("attempt-*/entry.dll")
            business=pe.read_bytes()
            audit(pe,sample,label,result,(set(files)-{"entry"})|{"__main__"})
            (result/"business-pe.sha256").write_text(hashlib.sha256(business).hexdigest())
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
        print("NATIVE_ORDERED_DAG",label,sample,"exact" if expect is None else "explicit-owner-refusal",value[0],hashlib.sha256(value[1]).hexdigest(),flush=True)

case=os.environ["SAMPLE"];special=case in live["CASES"];files=(live["graph"] if special else f["graph_extra"])(case)
base=OUT/case;base.mkdir()
with tempfile.TemporaryDirectory() as td:
    work=Path(td)/"source";make(files,work)
    checked=[obs([cp,"-IBS","-c","import sys;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],work,base/n) for cp,n in ((CP39,"cp39"),(CP312,"cp312"))];cp=checked[0]
    assert checked[1]==cp and cp[0]==0 and cp[1] and cp[2]==b"",(case,checked)
    old=obs([OLD,"--native","run",work/"entry.py"],work,base/"old-jit");new=obs([NEW,"--native","run",work/"entry.py"],work,base/"new-jit")
    assert old==new and (special or case=="unknown_layout" or new==cp),(case,old,new,cp)
    print("JIT",case,"CP39+CP312",new==cp,flush=True)
if not special: native("baseline",OLD,OLDRT,files,case,cp,"static",base)
expect=(live["CASES"][case][1] if special else b"" if case=="capture_after" else "static" if case.startswith("unknown_") else None)
native("candidate",NEW,NEWRT,files,case,cp,expect,base)
