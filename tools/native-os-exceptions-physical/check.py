"""Exact immutable default native OS exception baseline; diagnosis != compatibility."""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,sys,tempfile
from contextlib import redirect_stdout
import io

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
cases=json.loads((H/"cases.json").read_bytes())
frozen={"control_plain":"513f6fa78da7fb741817fe14e7e8421ca11dc632807b446403beb59fff4fca3f","control_timeout":"49db4d366c306ecdf2fd489d885bd25dbd90ea42a8b0d1904930f5450c241ad4","control_derived":"64b57d788e285cd4c95e46fd6beb3a1dfb517293355107ae333f164d1f88b0d2","control_derived_args":"d8798adb3ada327e17569363a70083405852ca46cb42a2622c4f1e2449a4899b","control_os_fields":"f881c20e0dbf181368f8bec87ca85ff878a62ff9cebb4174e8f58d2ac4f50473","control_os_errno":"451f45fe5a38b7ee2e9324ee26ba1cb09ae747fd5032574b759ee0ea5fac36b5","control_file_errno":"5e628fd58b655ae83fb2ddb9814192b42c114575e5ae096b9a06807f03b47ab6","control_shadow":"4cd76087c6254176f004e34ee725b5943437bff3a595e3e58f512652726b1fa9","missing_ConnectionError":"90f434fce12531b0bafd597020b879d588a0714217303f131a957868830079c6","missing_BrokenPipeError":"7db54c49c08bce76d1dce279120f1e5fdbdcfeac88ebae4ec2621c1c4c6e7acf","missing_ConnectionAbortedError":"3cb37c44aa2183522581393f36b584efc2540ee826257ceb36fd2198484f7aeb","missing_ConnectionRefusedError":"49b784597fc14cae3630cdb7ebe991c38135ac618912504a21ec741890f63bbc","missing_ConnectionResetError":"9d192b6c8feb20772fc0e5ac6e7c03cf6d978bb23f52505631b472f03c3908e9","missing_tuple":"80a94ab4488107bc721fe540999c110b63e7bc27ae46a0fca5dc7096f6bffb52","missing_derived":"8afd5ad8211d0b6a3959c80a9a941027fce7ab25ad6544609d03aa9793739e74","missing_args":"d4d876012d05317648b9d84d561f2d349abe50145154966b9f9f61484e72f348","control_unknown":"684bc77ae4c79f93304ddc3e250df8dc31569f6666283e3f4d3c4cf47e23d95c"}
assert all(hashlib.sha256(cases[k]["source"].encode()).hexdigest()==v for k,v in frozen.items())
h=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,audit,provenance,payload=(h[k] for k in ("digest","run","audit","provenance","verify_payload"))
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")
cp={"39":str(Path(CP39).resolve()),"312":str(Path(CP312).resolve())}
connection=("ConnectionError","BrokenPipeError","ConnectionAbortedError","ConnectionRefusedError","ConnectionResetError")
exact={*("missing_"+n for n in connection),"missing_tuple","strict_tuple","kwargs","control_plain","control_timeout","control_shadow"}
static={"missing_derived","control_unknown","direct_bases"}
dynamic_bases={"alias_base","qualified_base","explicit_instance_base"}
errno_boundary={"missing_args","control_os_errno","control_file_errno"}
old_output={
"control_derived":b"lineage True True True ()\nsame True\nlineage True True True (None,)\nsame True\nlineage True True True ('x',)\nsame True\nlineage True True True ('owned',)\nsame True\ncustom owned\n",
"control_derived_args":b"args (32, 'closed') Child True\nfields absent absent absent absent\nargs (32, 'closed') WithInit True\nfields absent absent absent absent\ncustom 32\n",
"control_os_fields":b"fields () absent absent absent absent\nfields (None,) absent absent absent absent\nfields ('x',) absent absent absent absent\nfields ('x',) absent absent absent absent\n",
"fields_boundary":b"True ('closed',) absent absent absent absent\n"*5}


def raw(label,p):
    for suffix,value in (("stdout",p.stdout),("stderr",p.stderr),("status",str(p.returncode).encode()+b"\n")):
        (OUT/(label+"."+suffix)).write_bytes(value)
    print("RAW",label,p.returncode,p.stdout,p.stderr[:12000],
          "stderr_B",len(p.stderr),"stderr_sha256",hashlib.sha256(p.stderr).hexdigest(),flush=True)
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

def type_token(meta,token):
    table=token>>24;rid=token&0xffffff
    assert table in (1,2,27) and 1<=rid<=len(meta["tables"][table]),hex(token)
    row=meta["tables"][table][rid-1];string=meta["string"]
    if table==27:return "TypeSpec:"+meta["signature"](row[0])
    return string(row[2])+"."+string(row[1])

def eh_clauses(meta):
    tables,string,u,off=(meta[k] for k in ("tables","string","u","off"))
    result=[]
    for row in tables[6]:
        if not row[0]:continue
        method=string(row[3]);start=off(row[0]);header=u(start,2)
        if header&3!=3 or not header&8:continue
        code_size=u(start+4)
        sec=(start+(header>>12)*4+code_size+3)&~3
        while True:
            kind=u(sec,1);fat=bool(kind&64)
            assert kind&63==1,(method,kind)
            size=u(sec+1,3 if fat else 1);stride=24 if fat else 12
            assert size>=4 and not (size-4)%stride
            for c in range(sec+4,sec+size,stride):
                if fat:flags,tryoff,trylen,handleroff,handlerlen,target=(u(c+4*j) for j in range(6))
                else:flags,tryoff,trylen,handleroff,handlerlen,target=u(c,2),u(c+2,2),u(c+4,1),u(c+5,2),u(c+7,1),u(c+8)
                assert tryoff+trylen<=code_size and handleroff+handlerlen<=code_size
                result.append([method,flags,tryoff,trylen,handleroff,handlerlen,
                               type_token(meta,target) if flags==0 else target])
            if not kind&128:break
            sec=(sec+size+3)&~3
    return result

def native_register(pe,manifest,label,names):
    m=metadata(pe);clauses=eh_clauses(m)
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    assert q.returncode==0,q.stderr
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    calls=[];targets=[]
    for method in d["methods"]:
        for i in (method.get("body") or {}).get("instructions",[]):
            target=i.get("target",{});name=target.get("name","")
            if target:targets.append([method["method"]["name"],i["offset"],target])
            if target.get("owner")=="RyuPy.Runtime.PyModules" and name.startswith("Register"):
                calls.append([method["method"]["name"],i["offset"],target])
    assert calls
    actual_eh={x[-1] for x in clauses if x[1]==0}
    if label in {"missing_"+n for n in connection}:
        n=label.removeprefix("missing_")
        assert {"RyuPy.Runtime.Py"+n,"RyuPy.Runtime.PyConnectionError","RyuPy.Runtime.PyFileNotFoundError"}<=actual_eh,(label,actual_eh)
        assert any(t[2].get("name")=="MatchDynamicException" and t[2].get("owner")=="RyuPy.Runtime.PyErrors" for t in targets),(label,targets)
        print("ACTUAL_DYNAMIC_MATCH",label,[t for t in targets if t[2].get("name")=="MatchDynamicException"],flush=True)
    if label in {"missing_tuple","strict_tuple"}:
        assert {"RyuPy.Runtime.Py"+n for n in ("BrokenPipeError","ConnectionAbortedError","ConnectionResetError","ConnectionError","OSError","Exception")}<=actual_eh,(label,actual_eh)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    (OUT/(label+"-eh.json")).write_text(json.dumps(clauses,indent=2))
    print("ACTUAL_ENTRY_PE",label,digest(pe),"registered",calls,"explicit_EH",clauses,flush=True)

def runtime_proof(pe,label):
    m=metadata(pe);classes={}
    for row in m["tables"][2]:
        name=m["string"](row[1]);namespace=m["string"](row[2])
        if namespace!="RyuPy.Runtime" or name not in ["PyOSError","PyException","PyBaseException","PyTimeoutError","PyFileNotFoundError","PyFileExistsError",*("Py"+x for x in connection)]:continue
        parent=row[3];tag=parent&3;rid=parent>>2
        classes[name]=None if not parent else type_token(m,([2,1,27][tag]<<24)|rid)
    assert classes["PyOSError"]=="RyuPy.Runtime.PyException"
    assert classes["PyTimeoutError"]=="RyuPy.Runtime.PyOSError"
    assert classes["PyFileNotFoundError"]=="RyuPy.Runtime.PyOSError"
    assert classes["PyConnectionError"]=="RyuPy.Runtime.PyOSError",classes
    for n in connection[1:]:assert classes["Py"+n]=="RyuPy.Runtime.PyConnectionError",classes
    print("ACTUAL_RUNTIME_OS_TYPES",label,digest(pe),classes,flush=True)

provenance.__globals__["verify_register"]=native_register
provenance.__globals__["verify_runtime_abi"]=runtime_proof

def one(key,case):
    label=key;source=case["source"].encode()
    with tempfile.TemporaryDirectory(prefix="os-exception-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp); src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        print("SOURCE_SHA",label,digest(entry),len(source),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env)) for t,exe in cp.items()}
        assert all(p.returncode==0 and not p.stderr for p in refs.values()),"CP oracle must genuinely complete"
        print("CP_VERSION_EQUAL",label,triple(refs["39"])==triple(refs["312"]),flush=True)
        jits=[raw("jit-"+label+"-pic"+pic,run([CLI,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=180)) for pic in ("0","1")]
        print("JIT_EXACT",label,[[triple(p)==triple(refs[t]) for t in cp] for p in jits],flush=True)
        build=raw("build-"+label,run([CLI,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=1000))
        assert entry.read_bytes()==source
        if build.returncode:
            artifacts=list(dest.rglob("entry.dll"))+list(dest.rglob("*.ilc.rsp"))+list(dest.rglob("entry.onefile/entry"))
            first=re.search(rb"\[E\d+\] Error: [^\n]+",build.stderr)
            print("STATIC_FAILURE_STAGE",label,build.returncode,first.group(0) if first else None,[str(x) for x in artifacts],flush=True)
            if build.returncode==1 and first and first.group(0).startswith(b"[E0100]") and not artifacts:
                assert label in static|dynamic_bases,(label,first)
                assert all(p.returncode==1 and b"[E0100]" in p.stderr and not p.stdout for p in jits),label
                if label in {"missing_derived","direct_bases"}:
                    assert "连接类OSError的用户派生尚未支持".encode() in build.stderr
                print("STATIC_REJECTION_NOT_COMPATIBLE",label,flush=True);return
            raise AssertionError(("unclassified build failure",label,artifacts))
        assert label not in static,(label,"unexpected PE for static guard")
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
        native=raw("moved-"+label,run([binary],ambient,clean,timeout=180))
        audit(binary,work,ambient,clean,lambda p:semantic(p)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        print("NATIVE_MOVED_DIFF",label,{"cp39":triple(native)==triple(refs["39"]),"cp312":triple(native)==triple(refs["312"]),"jit_exact":[triple(native)==triple(p) for p in jits],"jit_semantic":[semantic(native)==semantic(p) for p in jits]},flush=True)
        assert all(triple(native)==triple(p) for p in jits),(label,"JIT/moved differs")
        assert triple(refs["39"])==triple(refs["312"]),label
        if label in exact:
            assert triple(native)==triple(refs["39"]),(label,"not dual CP exact")
        elif label in errno_boundary:
            prefix=b"errno 32\n" if label=="control_os_errno" else b""
            assert triple(native)==(1,prefix,b"NotImplementedError: dynamic OSError errno/filename construction is not implemented\n"),label
        elif label in old_output:
            assert triple(native)==(0,old_output[label],b"") and native.stdout!=refs["39"].stdout,label
        elif label in dynamic_bases:
            assert native.returncode==1 and not native.stdout and any(x in native.stderr for x in (
                b"runtime bases currently require an ordinary user class",
                b"instance classes currently require an ordinary user class or object base",
                b"dynamic exception inheritance requires a compiled exception factory")),label
        else:raise AssertionError(("unclassified",label))

failed=False
for key,case in cases.items():
    if key not in {"missing_derived","control_unknown","direct_bases","explicit_instance_base"}:continue
    try:one(key,case)
    except Exception as exc:
        import traceback
        traceback.print_exc();print("DIAGNOSTIC_INCOMPLETE",key,repr(exc),flush=True);failed=True
assert not failed,"diagnostic incomplete"
print("DIAGNOSTIC_COMPLETE_NOT_A_COMPATIBILITY_CLAIM",GROUP,flush=True)
