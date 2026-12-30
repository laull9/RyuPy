"""Exact-product general sorted baseline: original source, raw outcomes, managed PE/ILC/moved receipts.
Diagnostic observations only; no timing or RSS."""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,subprocess,sys,tempfile
from contextlib import redirect_stdout
import io

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
original_cases=json.loads((H/"cases.json").read_bytes())
cases={"callback_order":original_cases["callback_order"],
       "literal_bool":dict(group="core",required=True,expectCP=True,source=(H/"literal_bool.py").read_bytes().decode())}
assert hashlib.sha256(cases["callback_order"]["source"].encode()).hexdigest()=="93d7407f57890da9091967bd911e181a221dbbb353b9e77888dcb0341fa7375c"
h=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,audit,provenance,payload=(h[k] for k in ("digest","run","audit","provenance","verify_payload"))
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")
cp={"39":str(Path(CP39).resolve()),"312":str(Path(CP312).resolve())}


def raw(label,p):
    for suffix,value in (("stdout",p.stdout),("stderr",p.stderr),("status",str(p.returncode).encode()+b"\n")):
        (OUT/(label+"."+suffix)).write_bytes(value)
    print("RAW",label,p.returncode,p.stdout,p.stderr[:18000],
          "stdout_B",len(p.stdout),"stderr_B",len(p.stderr),
          "stdout_sha256",hashlib.sha256(p.stdout).hexdigest(),
          "stderr_sha256",hashlib.sha256(p.stderr).hexdigest(),flush=True)
    return p

def triple(p):return p.returncode,p.stdout,p.stderr
def semantic(p):return p.returncode,p.stdout,p.stderr if p.returncode==0 else p.stderr.splitlines()[-1:]

def metadata(pe):
    reader=ROOT/"tests/validation/source_provenance/ci/pe_metadata.py"
    assert digest(reader)=="a43bf4bb9e89ceb169b89a67c8817e8cf2312429cb251a0f36f1b9da8f469bc3"
    saved=sys.argv[:];sys.argv=[str(reader),str(pe)]
    try:
        with redirect_stdout(io.StringIO()):return runpy.run_path(str(reader))
    finally:sys.argv=saved

def runtime_abi(pe,label):
    m=metadata(pe);tables,string,sig=m["tables"],m["string"],m["signature"]
    actual={}
    for i,row in enumerate(tables[2]):
        owner=(string(row[2]),string(row[1]))
        if owner not in (("RyuPy.Runtime","PyOps"),("RyuPy.Runtime","PySort")):continue
        end=tables[2][i+1][5] if i+1<len(tables[2]) else len(tables[6])+1
        for method in tables[6][row[5]-1:end-1]:
            name=string(method[3])
            if (owner[1],name) not in (("PyOps","BuiltinSortedKw"),("PySort","SortBy")):continue
            assert method[2]&0x10 and method[0] and name not in actual
            actual[name]=sig(method[4])
    assert set(actual)=={"BuiltinSortedKw","SortBy"} and actual["BuiltinSortedKw"]=="00031c1d1c1d0e1d1c" and actual["SortBy"],actual
    print("ACTUAL_RUNTIME_SORTED_METHODDEFS",label,digest(pe),actual,flush=True)

def native_register(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    assert q.returncode==0,q.stderr
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[];sites=[]
    for m in d["methods"]:
        instructions=(m.get("body") or {}).get("instructions",[])
        sorted_names=[i["offset"] for i in instructions if i.get("string")=="sorted"]
        routes=[]
        for i in instructions:
            t=i.get("target",{}); n=t.get("name",""); owner=t.get("owner","")
            if owner=="RyuPy.Runtime.PyModules" and n.startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
            if owner.startswith("RyuPy.Runtime.") and (
                    n.startswith(("Call","Prepare","GetAttr","Invoke")) or n=="BindArgs"):
                routes.append([i["offset"],t])
        if sorted_names and routes:sites.append(dict(method=m["method"]["name"],sorted_literals=sorted_names,routes=routes))
    assert regs and sites,(label,regs,sites)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,sites=sites),indent=2))
    print("ACTUAL_ENTRY_PE",label,digest(pe),"registered",regs,"sorted_literal_methods",
          [(s["method"],s["sorted_literals"],len(s["routes"])) for s in sites],flush=True)
    # This is actual metadata and IL on the staged PE, not a dynamic invocation counter.

provenance.__globals__["verify_register"]=native_register
provenance.__globals__["verify_runtime_abi"]=runtime_abi

def original_source(case):
    if "path" not in case:return case["source"].encode()
    p=ROOT/case["path"]
    blob=subprocess.check_output(["git","hash-object",p],cwd=ROOT,text=True).strip()
    assert blob==case["blob"],(p,blob)
    source=p.read_bytes()
    if "sha256" in case:assert hashlib.sha256(source).hexdigest()==case["sha256"]
    return source

def one(label,case):
    source=original_source(case)
    with tempfile.TemporaryDirectory(prefix="sorted-baseline-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp);src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        assert entry.read_bytes()==source
        print("SOURCE_SHA",label,digest(entry),len(source),"original",case.get("path"),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env,timeout=300)) for t,exe in cp.items()}
        if label=="callback_order":
            # Original 52724643667/job163178764657 genuine CP3.9 failure:
            # stderr SHA 62f4634d... at the old actual temp path; retain exact trace at this actual path.
            expected_39=(f'Traceback (most recent call last):\n  File "{entry}", line 14, in <module>\n'
                         '    result = sorted(source, key=key, reverse=Reverse())\n'
                         'TypeError: an integer is required (got type Reverse)\n').encode()
            assert triple(refs["39"])==(1,b"",expected_39),("CP39 original error changed",triple(refs["39"]))
            assert refs["312"].returncode==0 and refs["312"].stderr==b"" and len(refs["312"].stdout)==197
            assert hashlib.sha256(refs["312"].stdout).hexdigest()=="c40940a45623736679d7fc611eadb3483beba48a5c84d7318c087f1a4c220911"
            print("ORIGINAL_CP39_REVERSE_VERSION_BOUNDARY_FULL_RAW_VERIFIED",label,flush=True)
        else:
            assert all(p.returncode==0 for p in refs.values()),("CP input did not complete",label)
            assert triple(refs["39"])==triple(refs["312"]),("independent literal-bool CP versions differ",label)
        print("CP_VERSION_EQUAL",label,triple(refs["39"])==triple(refs["312"]),flush=True)
        jits=[raw("jit-"+label+"-pic"+pic,run([CLI,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=300)) for pic in ("0","1")]
        print("JIT_EXACT",label,[[triple(p)==triple(refs[t]) for t in cp] for p in jits],flush=True)
        assert semantic(jits[0])==semantic(jits[1]),("PIC state changed observable result",label)
        build=raw("build-"+label,run([CLI,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=1000))
        assert entry.read_bytes()==source and original_source(case)==source
        if build.returncode:
            artifacts=list(dest.rglob("entry.dll"))+list(dest.rglob("*.ilc.rsp"))+list(dest.rglob("entry.onefile/entry"))
            first=re.search(rb"\[E\d+\] Error: [^\n]+",build.stderr)
            print("STATIC_FAILURE_STAGE",label,build.returncode,first.group(0) if first else None,[str(x) for x in artifacts],flush=True)
            assert not case.get("required") and build.returncode==1 and first and not artifacts,("unclassified or mandatory build failure",label,artifacts)
            # Existing independently diagnosed boundary only: do not claim a physical product.
            print("STATIC_BOUNDARY_NO_PE_OR_ILC",label,flush=True)
            return
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        proof=provenance(dest,dist/"entry",RUNTIME_SHA,label,None)
        assert list(bundle.iterdir())==[bundle/"entry"]
        proof.update(payload(dist,bundle/"entry",src/"replay",env))
        print("ACTUAL_ILC_ONEFILE",label,json.dumps(proof,sort_keys=True),flush=True)
        moved=work/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src);assert not src.exists() and list(moved.iterdir())==[binary]
        assert binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==proof["launcher_sha256"]
        scratch=work/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=raw("moved-"+label,run([binary],ambient,clean,timeout=300))
        audit(binary,work,ambient,clean,lambda p:semantic(p)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        result={"cp39":triple(native)==triple(refs["39"]),"cp312":triple(native)==triple(refs["312"]),
                "jit_exact":[triple(native)==triple(p) for p in jits],"jit_semantic":[semantic(native)==semantic(p) for p in jits]}
        print("NATIVE_MOVED_DIFF",label,result,flush=True)
        assert all(result["jit_semantic"]),("physical result differs from actual JIT",label,result)
        if case.get("expectCP"):
            assert result["cp39"] and result["cp312"] and all(result["jit_exact"]),("original workload differs",label,result)

failed=False
for key,case in cases.items():
    if case["group"]!=GROUP:continue
    try:one(key,case)
    except Exception as exc:
        import traceback
        traceback.print_exc();print("DIAGNOSTIC_INCOMPLETE",key,repr(exc),flush=True);failed=True
assert not failed,"diagnostic incomplete"
print("SORTED_BASELINE_DIAGNOSTIC_COMPLETE_NOT_TIMING_OR_RSS",GROUP,flush=True)
