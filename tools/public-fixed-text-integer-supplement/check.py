"""Supplemental exact b199 text/integer control: unchanged original source, actual version split and native physical receipt."""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,subprocess,sys,tempfile
from contextlib import redirect_stdout
import io

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
cases=json.loads((H/"cases.json").read_bytes())
frozen={"cp312-text_integer":[0,5679,0,"669f6721c457f4c6a6208dc8e31233600f3434924da97ef9370056657466eaa0","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"]}
assert len(frozen)==1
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
    if label in frozen:
        observed=[p.returncode,len(p.stdout),len(p.stderr),hashlib.sha256(p.stdout).hexdigest(),hashlib.sha256(p.stderr).hexdigest()]
        assert observed==frozen[label],("original identity_dynamic changed",label,observed,frozen[label])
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
    defs={}
    wanted={("PyBuiltinFormat","Invoke"),("PyBuiltinFormat","Format"),("PyBuiltinFormat","Float"),("PyBuiltinFormat","GeneralFloat"),("PyStringTemplate","Format")}
    for i,row in enumerate(tables[2]):
        namespace,owner=string(row[2]),string(row[1])
        if namespace!="RyuPy.Runtime":continue
        end=tables[2][i+1][5] if i+1<len(tables[2]) else len(tables[6])+1
        for method in tables[6][row[5]-1:end-1]:
            name=string(method[3])
            if (owner,name) not in wanted:continue
            key=owner+"."+name
            assert method[2]&0x10 and method[0] and key not in defs
            defs[key]=sig(method[4])
    assert set(defs)=={a+"."+b for a,b in wanted},defs
    assert defs["PyBuiltinFormat.Invoke"]=="00021c1d1c1d0e",defs
    assert defs["PyBuiltinFormat.Format"]=="00031c1c1c0e",defs
    assert defs["PyBuiltinFormat.Float"]=="00021c0d0e",defs
    assert defs["PyStringTemplate.Format"]=="00041c1c1d1c1d0e1d1c",defs
    print("ACTUAL_PUBLIC_FORMAT_RUNTIME_METHODDEFS",label,digest(pe),defs,flush=True)

def native_register(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    if q.returncode:
        print("ACTUAL_PE_DECODER_REJECTED",label,q.returncode,q.stderr,flush=True)
        raise AssertionError(("original decoder failed; no physical proof claimed",label))
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[];sites=[]
    for m in d["methods"]:
        instructions=(m.get("body") or {}).get("instructions",[])
        calls=[(i["offset"],i.get("string")) for i in instructions if i.get("string")=="format"]
        routes=[]
        for i in instructions:
            t=i.get("target",{});n=t.get("name","");owner=t.get("owner","")
            if owner=="RyuPy.Runtime.PyModules" and n.startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
            if owner.startswith("RyuPy.Runtime.") and (n.startswith(("Call","Prepare","GetAttr","Invoke","Builtin","GetBuiltin")) or n in ("FormatValue","BindArgs")):
                routes.append([i["offset"],t])
        if calls and routes:sites.append(dict(method=m["method"]["name"],names=calls,routes=routes))
    assert regs and sites,(label,regs,sites)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,sites=sites),indent=2))
    print("ACTUAL_ENTRY_PUBLIC_FORMAT_PE",label,digest(pe),"registered",regs,"sites",
          [(s["method"],s["names"],len(s["routes"])) for s in sites],flush=True)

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
    with tempfile.TemporaryDirectory(prefix="public-fixed-baseline-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp);src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        assert entry.read_bytes()==source
        if label=="identity_dynamic":assert digest(entry)=="221215dc396b735018682b131d7e02dbb306e9399f002048332ab9a4217a8fca"
        print("SOURCE_SHA",label,digest(entry),len(source),"original",case.get("path"),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env,timeout=300)) for t,exe in cp.items()}
        assert label=="text_integer" and digest(entry)=="48026a4f866edc71cdfc569575fec4eef62f467dc601830a6062fc97ba619ccf"
        old,new=refs["39"],refs["312"]
        assert old.returncode==1 and len(old.stdout)==172 and hashlib.sha256(old.stdout).hexdigest()=="55610a3aca90484e4f05b510440550de65805f539b0d7930914a4460e13e479a"
        # Full traceback actual path is checked against the current fixture, not normalized into raw equality.
        expected=b'Traceback (most recent call last):\n  File "'+os.fsencode(entry)+b'", line 5, in <module>\n    print(repr(value), repr(spec), repr(format(value, spec)))\nValueError: \'=\' alignment not allowed in string format specifier\n'
        assert old.stderr==expected,(old.stderr,expected)
        assert new.returncode==0 and not new.stderr
        print("ORIGINAL_CP39_VERSION_DIVERGENCE",label,str(entry),len(old.stderr),hashlib.sha256(old.stderr).hexdigest(),flush=True)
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
        assert all(result["jit_exact"]),("physical raw differs from actual JIT",label,result)
        if case.get("mode")=="identity-old":
            assert native.returncode==1 and b"this float specification is not supported yet" in native.stderr
        elif case.get("expectComplete"):assert native.returncode==0,("native baseline did not complete",label)
        if case.get("mode")=="target":
            count={"fixed_numeric":189,"fixed_padding":72,"template_fixed":4}[label]
            assert all(p.returncode==0 for p in refs.values())
            assert all(b"NotImplementedError" not in p.stdout for p in refs.values())
            assert native.stdout.count(b"NotImplementedError")==count,(label,count,native.stdout)
            print("OLD_EXPLICIT_FIXED_NI",label,count,flush=True)
        print("DIAGNOSTIC_CLASS",label,case.get("mode"),result,flush=True)

failed=False
for key,case in cases.items():
    if case["group"]!=GROUP:continue
    try:one(key,case)
    except Exception as exc:
        import traceback
        traceback.print_exc();print("DIAGNOSTIC_INCOMPLETE",key,repr(exc),flush=True);failed=True
assert not failed,"diagnostic incomplete"
print("PUBLIC_FIXED_TEXT_INTEGER_SUPPLEMENT_NOT_PRODUCT_COMPATIBILITY",GROUP,flush=True)
