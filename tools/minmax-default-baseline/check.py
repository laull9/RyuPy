"""Exact-product general minmax baseline: original source, raw outcomes, managed PE/ILC/moved receipts.
Diagnostic observations only; no timing or RSS."""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,subprocess,sys,tempfile
from contextlib import redirect_stdout
import io

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
cases=json.loads((H/"cases.json").read_bytes())
# Frozen original source controls and actual old raw (52751404949 plus unchanged baseline).
frozen={"cp39-ordinary_iterator":[0,177,0,"e4a48f0739059101e44b25a21bf112ba122102aa0e87a9eb1919690f3683d8e2","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-ordinary_iterator":[0,177,0,"e4a48f0739059101e44b25a21bf112ba122102aa0e87a9eb1919690f3683d8e2","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-ordinary_iterator-pic0":[0,192,0,"70e4794462d132537213f392a603bd14a409043f57d7ab6128862dd789df5514","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-ordinary_iterator-pic1":[0,192,0,"70e4794462d132537213f392a603bd14a409043f57d7ab6128862dd789df5514","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-ordinary_iterator":[0,192,0,"70e4794462d132537213f392a603bd14a409043f57d7ab6128862dd789df5514","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-empty_defaults":[0,216,0,"0d7cfdc475da8e9b610ce431ba68fc2f15b87f50e5af3ff3a63f752d6b8829ba","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-empty_defaults":[0,216,0,"0d7cfdc475da8e9b610ce431ba68fc2f15b87f50e5af3ff3a63f752d6b8829ba","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-empty_defaults-pic0":[0,216,0,"0d7cfdc475da8e9b610ce431ba68fc2f15b87f50e5af3ff3a63f752d6b8829ba","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-empty_defaults-pic1":[0,216,0,"0d7cfdc475da8e9b610ce431ba68fc2f15b87f50e5af3ff3a63f752d6b8829ba","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-empty_defaults":[0,216,0,"0d7cfdc475da8e9b610ce431ba68fc2f15b87f50e5af3ff3a63f752d6b8829ba","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-native_values":[0,154,0,"3be3a73704a3eed7d301ee9e738a98d0c7e0c3ef26383870bf581c1102b5badb","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-native_values":[0,154,0,"3be3a73704a3eed7d301ee9e738a98d0c7e0c3ef26383870bf581c1102b5badb","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-native_values-pic0":[0,154,0,"3be3a73704a3eed7d301ee9e738a98d0c7e0c3ef26383870bf581c1102b5badb","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-native_values-pic1":[0,154,0,"3be3a73704a3eed7d301ee9e738a98d0c7e0c3ef26383870bf581c1102b5badb","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-native_values":[0,154,0,"3be3a73704a3eed7d301ee9e738a98d0c7e0c3ef26383870bf581c1102b5badb","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-multiarg_default":[0,1428,0,"27f79b37a08839132e77365f1c16bac6abb6f6bdac1697c8c48ac3db23df91f7","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-multiarg_default":[0,1428,0,"27f79b37a08839132e77365f1c16bac6abb6f6bdac1697c8c48ac3db23df91f7","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-multiarg_default-pic0":[0,862,0,"e276d0c26d0102ae6a84ffb80f8c328e48d81e0173c8ff95d59ff5054ed5599c","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-multiarg_default-pic1":[0,862,0,"e276d0c26d0102ae6a84ffb80f8c328e48d81e0173c8ff95d59ff5054ed5599c","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-multiarg_default":[0,862,0,"e276d0c26d0102ae6a84ffb80f8c328e48d81e0173c8ff95d59ff5054ed5599c","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-keyword_guard_controls":[0,814,0,"5be8b9de730cd52a5441796c29cf5ab42b355682b96c5c5da23649b473993f8a","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-keyword_guard_controls":[0,814,0,"5be8b9de730cd52a5441796c29cf5ab42b355682b96c5c5da23649b473993f8a","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-keyword_guard_controls-pic0":[0,558,0,"dd80e997ae98287985312e5a756e7ea2ec38e1593d00bd5daca21c504739a17e","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-keyword_guard_controls-pic1":[0,558,0,"dd80e997ae98287985312e5a756e7ea2ec38e1593d00bd5daca21c504739a17e","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-keyword_guard_controls":[0,558,0,"dd80e997ae98287985312e5a756e7ea2ec38e1593d00bd5daca21c504739a17e","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-old_boundaries":[0,482,0,"c60aaf4e041ff5bc20f165a1abe9d3d87846ebf977e6c1f3beab6f4f75120c26","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-old_boundaries":[0,486,0,"e88d6ec383d65882662021a9edd71526f628f3865524435fc52cfdb3590c1ee4","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-old_boundaries-pic0":[0,409,0,"b4c97b118752834df402aed5e1f6d1e21625d1cda34f9b7503f9f40c5277a82f","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-old_boundaries-pic1":[0,409,0,"b4c97b118752834df402aed5e1f6d1e21625d1cda34f9b7503f9f40c5277a82f","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-old_boundaries":[0,409,0,"b4c97b118752834df402aed5e1f6d1e21625d1cda34f9b7503f9f40c5277a82f","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-rejected_cursor":[0,183,0,"cd454c83b140a776f55259a98e754f7ecf46d219bc6531e2dce140aedcab083d","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-rejected_cursor":[0,183,0,"cd454c83b140a776f55259a98e754f7ecf46d219bc6531e2dce140aedcab083d","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-rejected_cursor-pic0":[0,140,0,"6a6d38e44dc16af4ef591ec6e2c6e183dff4406592bf64d54cc20cef961823ed","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-rejected_cursor-pic1":[0,140,0,"6a6d38e44dc16af4ef591ec6e2c6e183dff4406592bf64d54cc20cef961823ed","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-rejected_cursor":[0,140,0,"6a6d38e44dc16af4ef591ec6e2c6e183dff4406592bf64d54cc20cef961823ed","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-original_builtins":[0,167,0,"056d6d8e5b6d2bcad236a5b0d6dfb7ef38aea77c7fdc74ab7371ce2f19e1ad22","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-original_builtins":[0,167,0,"056d6d8e5b6d2bcad236a5b0d6dfb7ef38aea77c7fdc74ab7371ce2f19e1ad22","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-original_builtins-pic0":[0,167,0,"056d6d8e5b6d2bcad236a5b0d6dfb7ef38aea77c7fdc74ab7371ce2f19e1ad22","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-original_builtins-pic1":[0,167,0,"056d6d8e5b6d2bcad236a5b0d6dfb7ef38aea77c7fdc74ab7371ce2f19e1ad22","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-original_builtins":[0,167,0,"056d6d8e5b6d2bcad236a5b0d6dfb7ef38aea77c7fdc74ab7371ce2f19e1ad22","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-original_colorsys":[0,2815,0,"3a8112b1fcff803aac748c2abe315fb318d0bc53be53713aa2ba03c99f957148","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-original_colorsys":[0,2815,0,"3a8112b1fcff803aac748c2abe315fb318d0bc53be53713aa2ba03c99f957148","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-original_colorsys-pic0":[0,2815,0,"3a8112b1fcff803aac748c2abe315fb318d0bc53be53713aa2ba03c99f957148","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-original_colorsys-pic1":[0,2815,0,"3a8112b1fcff803aac748c2abe315fb318d0bc53be53713aa2ba03c99f957148","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-original_colorsys":[0,2815,0,"3a8112b1fcff803aac748c2abe315fb318d0bc53be53713aa2ba03c99f957148","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"]}
frozen_source={"ordinary_iterator":"573e45ae5a9448f4816a7df74065c703f1daf0764a0ef65fe831566631ef061a","empty_defaults":"42449f16c8cab3d9f21707306f22ddcc245af108dab2d8de5eab8f47d1cc0c04","native_values":"14c144edc5167507c8d2d290b971cf6e1479cdff1f4e6238673d46b97f5fc562","multiarg_default":"f114189cf80c46bc616eaed63db1aaf4b542b2ecf746b4836a84f055fe2dbe3c","keyword_guard_controls":"ce621b79b23bb976fad9cda2006cd3264770b59b6709f9a842f7b74917f654fe","old_boundaries":"702e54cf69717bb32567b7a4102a3303b1a2a9536a1ae4c4877257085f795916","rejected_cursor":"c4cc8eaf72ae49e24fda3e6d57ba195038adc179b5cf22169d65f7daf32b6dd3","original_builtins":"5bd12d195396296ba628b1a63f45ee700cf3aadc0b3caed1af60f8fff8aec8fd","original_colorsys":"3b83782ac3c727d3c95c4e689df84cf71d54ebeb701c89877efad1270e40eb04"}
assert len(frozen)==45 and len(frozen_source)==9
# Hold exact previous raw for both mixed fixtures, then require only the concrete guard effect.
old_boundary_native=b"""max_direction True ['lt:a:b', 'lt:b:c']
min_direction True ['lt:b:a', 'lt:c:a']
multiarg_default_old 3
empty min() arg is an empty sequence
missing min expected at least 1 argument, got 0
unknown min() got an unexpected keyword argument 'shadow'
empty max() arg is an empty sequence
missing max expected at least 1 argument, got 0
unknown max() got an unexpected keyword argument 'shadow'
tuple_default empty
"""
old_keywords_native=b"""mapping old 3 [3, 1]
unknown min() got an unexpected keyword argument 'shadow' []
missing min expected at least 1 argument, got 0 []
missing_unknown min() got an unexpected keyword argument 'shadow' []
empty True True []
multiarg valid 3 [3, 1, 2]
one iterable valid 3 [3, 1, 2]
mapping old 1 [3, 1]
unknown max() got an unexpected keyword argument 'shadow' []
missing max expected at least 1 argument, got 0 []
missing_unknown max() got an unexpected keyword argument 'shadow' []
empty True True []
multiarg valid 1 [3, 1, 2]
one iterable valid 1 [3, 1, 2]
"""
def output_receipt(stdout):
    return [0,len(stdout),0,hashlib.sha256(stdout).hexdigest(),hashlib.sha256(b"").hexdigest()]
expected=dict(frozen)
assert frozen["cp39-multiarg_default"]==frozen["cp312-multiarg_default"]
assert output_receipt(old_boundary_native)==frozen["moved-old_boundaries"]
assert output_receipt(old_keywords_native)==frozen["moved-keyword_guard_controls"]
assert old_boundary_native.count(b"multiarg_default_old 3\n")==1
new_boundary=old_boundary_native.replace(b"multiarg_default_old 3\n",b"multiarg_default_error Cannot specify a default for max() with multiple positional arguments []\n")
new_keywords=old_keywords_native
for kind,old_result in (("min",3),("max",1)):
    old_line=f"mapping old {old_result} [3, 1]\n".encode()
    assert new_keywords.count(old_line)==1
    generic=f"Cannot specify a default for {kind}() with multiple positional arguments".encode()
    # Old flattening does not identify duplicate default. It reaches the new general guard,
    # with that same general TypeError, not CPython's duplicate diagnosis.
    new_keywords=new_keywords.replace(old_line,b"mapping invalid "+generic+b" []\nduplicate "+generic+b" []\n")
for kind in ("jit-","moved-"):
    pic_suffixes=("-pic0","-pic1") if kind=="jit-" else ("",)
    for suffix in pic_suffixes:
        for label,receipt in (("old_boundaries",output_receipt(new_boundary)),
                              ("keyword_guard_controls",output_receipt(new_keywords)),
                              ("multiarg_default",frozen["cp39-multiarg_default"])):
            tag=kind+label+suffix
            assert frozen[tag]!=receipt
            expected[tag]=receipt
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
    if not label.startswith("build-"):
        observed=[p.returncode,len(p.stdout),len(p.stderr),hashlib.sha256(p.stdout).hexdigest(),hashlib.sha256(p.stderr).hexdigest()]
        assert label in expected and observed==expected[label],("target or unchanged raw mismatch",label,observed,expected.get(label))
        print("MINMAX_DEFAULT_RAW_RECEIPT",label,"old",frozen[label],"actual",observed,flush=True)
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
    for i,row in enumerate(tables[2]):
        if (string(row[2]),string(row[1])) != ("RyuPy.Runtime","PyOps"):continue
        end=tables[2][i+1][5] if i+1<len(tables[2]) else len(tables[6])+1
        for method in tables[6][row[5]-1:end-1]:
            name=string(method[3])
            if name!="BuiltinMinMax":continue
            assert method[2]&0x10 and method[0] and name not in defs
            defs[name]=sig(method[4])
    assert defs=={"BuiltinMinMax":"00041c0e1d1c1d0e1d1c"},defs
    print("ACTUAL_RUNTIME_MINMAX_METHODDEF",label,digest(pe),defs,flush=True)

def native_register(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    assert q.returncode==0,q.stderr
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[];sites=[]
    for m in d["methods"]:
        instructions=(m.get("body") or {}).get("instructions",[])
        minmax_names=[(i["offset"],i.get("string")) for i in instructions if i.get("string") in ("min","max")]
        routes=[]
        for i in instructions:
            t=i.get("target",{}); n=t.get("name",""); owner=t.get("owner","")
            if owner=="RyuPy.Runtime.PyModules" and n.startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
            if owner.startswith("RyuPy.Runtime.") and (
                    n.startswith(("Call","Prepare","GetAttr","Invoke")) or n=="BindArgs"):
                routes.append([i["offset"],t])
        if minmax_names and routes:sites.append(dict(method=m["method"]["name"],names=minmax_names,routes=routes))
    assert regs and sites,(label,regs,sites)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    if label=="original_colorsys":
        assert "colorsys" in {r["name"] for r in rows}, rows
        assert any({"min","max"}<={n for _,n in s["names"]} for s in sites),sites
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,sites=sites),indent=2))
    print("ACTUAL_ENTRY_MINMAX_PE",label,digest(pe),"registered",regs,"minmax_sites",
          [(s["method"],s["names"],len(s["routes"])) for s in sites],flush=True)
    # Actual staged IL/MethodRef and MethodDef; not a dynamic invocation counter.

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
    with tempfile.TemporaryDirectory(prefix="minmax-baseline-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp);src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        assert entry.read_bytes()==source
        if label in frozen_source:assert digest(entry)==frozen_source[label]
        print("SOURCE_SHA",label,digest(entry),len(source),"original",case.get("path"),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env,timeout=300)) for t,exe in cp.items()}
        if case.get("expectComplete"):assert all(p.returncode==0 for p in refs.values()),("CP input did not complete",label)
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
        if case.get("expectComplete"):assert native.returncode==0,("native baseline did not complete",label)
        if case.get("expectCP") or label=="multiarg_default":
            assert result["cp39"] and result["cp312"] and all(result["jit_exact"]),("original workload differs",label,result)

failed=False
for key,case in cases.items():
    if case["group"]!=GROUP:continue
    try:one(key,case)
    except Exception as exc:
        import traceback
        traceback.print_exc();print("DIAGNOSTIC_INCOMPLETE",key,repr(exc),flush=True);failed=True
assert not failed,"diagnostic incomplete"
print("MINMAX_BASELINE_DIAGNOSTIC_COMPLETE_NOT_TIMING_OR_RSS",GROUP,flush=True)
