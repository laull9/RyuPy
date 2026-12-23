"""A/B: default JIT and native Linux x64, existing explicit mode, no case-specific compiler logic."""
from pathlib import Path
import os,sys,tempfile,importlib.util,hashlib,subprocess,runpy
BASE,NEW,OLD,CP39,CP312,NEWRT,OLDRT,OUT=(Path(s).resolve(strict=True) for s in sys.argv[1:])
spec=importlib.util.spec_from_file_location("gate",BASE/"tests/validation/native/frozen_disjoint/aot.py")
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate);gate.STEM="entry"
factory=runpy.run_path(str(BASE/"tests/aot/ordinary_mi/function_value_controls.py"))
cases=("forward","inverse","compiled_function","native_function","retry","fresh_retry","public_rebind","same_name","active_provider")
expected={k:factory["output"](k) for k in cases}
negatives={k:b"module entered\n" for k in ("native_function","same_name","active_provider")}
negatives["retry"]=b"first failed\ndistinct True\nmodule entered\n"
def audit(pe,sample,label,result,modules):
    import json
    reader=BASE/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=subprocess.run([CP312,"-B",reader,pe,"old","actual-selected-source"],capture_output=True,timeout=180)
    assert q.returncode==0,(sample,q.stderr[-500:])
    m=json.loads(q.stdout);assert m["sha256"]==hashlib.sha256(pe.read_bytes()).hexdigest()
    methods={f["token"]:f for f in m["methods"]};[cold]=[f for f in methods.values() if f["method"]["name"]=="__init_functions"]
    ins=cold["body"]["instructions"];issued=[];capture=[];registered=set();seen=set()
    for i,node in enumerate(ins):
        ref=node.get("target",{})
        if node["opcode"]!="0x28" or ref.get("owner")!="RyuPy.Runtime.PyModules" or ref.get("name")!="RegisterSourceLocated":continue
        first=ins[i-16];fp=ins[i-8];ctor=ins[i-7]
        assert first["opcode"]=="0x72" and fp["opcode"]=="0xfe06" and ctor["target"]["owner"]=="RyuPy.Runtime.PyModuleInit"
        name=first["string"];assert name not in registered;registered.add(name)
        entry=methods[fp["token"]];before=entry["body"]["instructions"]
        for j,op in enumerate(before):
            rr=op.get("target",{})
            if rr.get("owner")!="RyuPy.Runtime.PyOps":continue
            meth=rr.get("name")
            if meth in ("PublishLinkedFunction","CaptureLinkedFunctionValue"):
                assert op["opcode"]=="0x28";seen.add((entry["token"],op["offset"] if "offset" in op else j))
                if meth=="PublishLinkedFunction":
                    assert before[j-1]["opcode"]=="0x72";issued.append([name,before[j-1]["string"]])
                else:
                    seq=before[j-3:j]
                    assert all(arg["opcode"]=="0x72" for arg in seq); capture.append([name,*[arg["string"] for arg in seq]])
    assert registered==modules
    count=sum(1 for f in methods.values() for i in (f.get("body") or {}).get("instructions",[]) if
        i.get("target",{}).get("owner")=="RyuPy.Runtime.PyOps" and i["target"].get("name") in ("PublishLinkedFunction","CaptureLinkedFunctionValue"))
    assert len(seen)==count
    if label=="baseline" or sample=="native_function": assert not issued and not capture,(issued,capture)
    else:
        definition="chooser" if sample in ("forward","inverse") else "incoming"
        alias="method" if sample in ("forward","inverse") else "read" if sample=="public_rebind" else "incoming"
        assert issued==[["defs",definition]] and capture==[["origin",alias,"defs",definition]],(issued,capture)
    (result/"actual-function-sites.json").write_text(json.dumps({"modules":sorted(registered),"issued":issued,"captured":capture},indent=2))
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
        assert value[0]==1 and value[1]==expected and b"linked class source binding requires a plain native value in the current class body" in value[2],(value,expected)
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
        print("NATIVE_CLASS_VALUE",label,sample,"exact" if expect is None else "explicit-owner-refusal",value[0],hashlib.sha256(value[1]).hexdigest(),flush=True)
for case,expected_bytes in expected.items():
    if case!=os.environ["SAMPLE"]:continue
    files=factory["graph"](case);base=OUT/case;base.mkdir()
    with tempfile.TemporaryDirectory() as td:
        work=Path(td)/"source";make(files,work)
        checked=[obs([cp,"-IBS","-c","import sys;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],work,base/n) for cp,n in ((CP39,"cp39"),(CP312,"cp312"))]
        old_expected=expected_bytes
        assert checked==[(0,old_expected,b""),(0,expected_bytes,b"")],(case,checked)
        old=obs([OLD,"--native","run",work/"entry.py"],work,base/"old-jit")
        new=obs([NEW,"--native","run",work/"entry.py"],work,base/"new-jit")
        assert old==new,(case,old,new)
        print("JIT",case,"CP39",new==checked[0],"CP312",new==checked[1],new[0],flush=True)
    if case in ("forward","inverse","fresh_retry"):
        early=b"first failed\ndistinct True\nmodule entered\n" if case=="fresh_retry" else b""
        native("baseline",OLD,OLDRT,files,case,checked[0],early,base)
    native("candidate",NEW,NEWRT,files,case,checked[0],negatives.get(case),base)
