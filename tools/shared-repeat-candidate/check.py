"""Exact candidate shared repeat; preserve all actual semantic/raw receipts, allocation measured separately."""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,subprocess,sys,tempfile
from contextlib import redirect_stdout
import io

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
cases=json.loads((H/"cases.json").read_bytes())
# Real original baseline raw receipts (52821034245); CP warning paths vary by source temp path.
old_raw={"cp39-strings":[0,13,0,"e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-strings":[0,13,0,"e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-strings-pic0":[0,13,0,"e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-strings-pic1":[0,13,0,"e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-strings":[0,13,0,"e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-ordinary":[0,2200,0,"5e9f12bbac0c81526f397cc890e468182c6ddf1e763b5c93ce27a215928f2d38","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-ordinary":[0,2200,0,"5e9f12bbac0c81526f397cc890e468182c6ddf1e763b5c93ce27a215928f2d38","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-ordinary-pic0":[0,2200,0,"5e9f12bbac0c81526f397cc890e468182c6ddf1e763b5c93ce27a215928f2d38","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-ordinary-pic1":[0,2200,0,"5e9f12bbac0c81526f397cc890e468182c6ddf1e763b5c93ce27a215928f2d38","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-ordinary":[0,2200,0,"5e9f12bbac0c81526f397cc890e468182c6ddf1e763b5c93ce27a215928f2d38","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-edge":[0,2045,0,"e46948d72382b4dcbda5c784d93ee2af10111818c72d7732a9b42ffb73a9b2b4","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-edge":[0,2045,0,"e46948d72382b4dcbda5c784d93ee2af10111818c72d7732a9b42ffb73a9b2b4","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-edge-pic0":[0,2045,0,"e46948d72382b4dcbda5c784d93ee2af10111818c72d7732a9b42ffb73a9b2b4","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-edge-pic1":[0,2045,0,"e46948d72382b4dcbda5c784d93ee2af10111818c72d7732a9b42ffb73a9b2b4","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-edge":[0,2045,0,"e46948d72382b4dcbda5c784d93ee2af10111818c72d7732a9b42ffb73a9b2b4","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-root_routes":[0,1186,616,"da52a25b6581134923609191f6125c4bc030f6f0ea954a2bf6a256cb2c35f137","3a65582cdeae95577db7ac157b43ae1ee004cb860818caf8b5fb728af720884f"],"cp312-root_routes":[0,1186,616,"da52a25b6581134923609191f6125c4bc030f6f0ea954a2bf6a256cb2c35f137","3a65582cdeae95577db7ac157b43ae1ee004cb860818caf8b5fb728af720884f"],"jit-root_routes-pic0":[0,1553,0,"311da1cea02471e54f7eee71180312da3163a06410272c6a4a578a10f9d7c428","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-root_routes-pic1":[0,1553,0,"311da1cea02471e54f7eee71180312da3163a06410272c6a4a578a10f9d7c428","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-root_routes":[0,1553,0,"311da1cea02471e54f7eee71180312da3163a06410272c6a4a578a10f9d7c428","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-other":[0,436,0,"623c54204c07178438c6d235a4f19fc58fb28837744dbf4c21efa3916dfc2fc3","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-other":[0,436,0,"623c54204c07178438c6d235a4f19fc58fb28837744dbf4c21efa3916dfc2fc3","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-other-pic0":[0,436,0,"623c54204c07178438c6d235a4f19fc58fb28837744dbf4c21efa3916dfc2fc3","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-other-pic1":[0,436,0,"623c54204c07178438c6d235a4f19fc58fb28837744dbf4c21efa3916dfc2fc3","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-other":[0,436,0,"623c54204c07178438c6d235a4f19fc58fb28837744dbf4c21efa3916dfc2fc3","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"]}
source_hashes={"strings":["6eb4ae05081bef0506ade9ffe79751598013998f0744bbe16a60d39d6a057c01",693],"ordinary":["a63b27ac877b4506f9c280d5ed37845bade835c179b47c9ae3e77524a9284ebd",631],"edge":["2076b9129ce8829c994ff5578b779f9b70eb113a6bcf7c936dda0edfa3904fed",700],"root_routes":["275612f3044bf978c6a14aea1916d04973ba4de4fdc8c904f13e86c46b6460d2",1194],"other":["0527d57298f4e1fe3a51f1c0bea64f37c607511b6f9c99747040e4cc4aae250e",345]}
assert len(old_raw)==25 and len(source_hashes)==5
frozen={k:v for k,v in old_raw.items() if k not in ("cp39-root_routes","cp312-root_routes")}
assert len(frozen)==23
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
    wanted={("PyOps","Binary"):"00031c081c1c",("PyPic","Binary"):"00041c08081c1c",("PyUnicodePoints","Repeat"):"00020e0e08",("PyOps","RepeatRootString"):"00021c0e1c"}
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
    assert defs=={a+"."+b:s for (a,b),s in wanted.items()},defs
    print("ACTUAL_REPEAT_RUNTIME_METHODDEFS",label,digest(pe),defs,flush=True)

def native_register(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    if q.returncode:
        print("ACTUAL_PE_DECODER_REJECTED",label,q.returncode,q.stderr,flush=True)
        raise AssertionError(("original decoder failed; no physical proof claimed",label))
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[];sites=[];root=[]
    for m in d["methods"]:
        instructions=(m.get("body") or {}).get("instructions",[])
        for j,i in enumerate(instructions):
            t=i.get("target",{});n=t.get("name","");owner=t.get("owner","")
            if owner=="RyuPy.Runtime.PyModules" and n.startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
            if (owner,n) in (("RyuPy.Runtime.PyOps","Binary"),("RyuPy.Runtime.PyPic","Binary")):
                expected="00031c081c1c" if owner.endswith("PyOps") else "00041c08081c1c"
                assert t["signature_hex"]==expected and i["opcode"]=="0x28",(label,i)
                sites.append(dict(method=m["method"]["name"],offset=i["offset"],target=t,previous=instructions[max(0,j-10):j]))
            if i.get("string") in ("__mul__","__rmul__"):
                root.append([m["method"]["name"],i["offset"],i["string"]])
    assert regs and sites,(label,regs,sites)
    if label=="root_routes":assert {r[2] for r in root}=={"__mul__","__rmul__"},root
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,binary=sites,root_descriptor_literals=root),indent=2))
    print("ACTUAL_ENTRY_REPEAT_PE",label,digest(pe),"registered",regs,"binary_sites",[(s["method"],s["offset"],s["target"]) for s in sites],"root_descriptor_literals",root,flush=True)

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
    with tempfile.TemporaryDirectory(prefix="repeat-baseline-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp);src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        assert entry.read_bytes()==source and [digest(entry),len(source)]==source_hashes[label],("original source changed",label)
        print("SOURCE_SHA",label,digest(entry),len(source),"original",case.get("path"),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env,timeout=300)) for t,exe in cp.items()}
        assert all(p.returncode==0 for p in refs.values()),("CP control did not complete",label)
        if label=="root_routes":
            # Exact previous warning lines, actual current fixture path checked independently. No normalization to claim raw hash equality.
            path=os.fsencode(entry)
            msg=b": DeprecationWarning: __index__ returned non-int (type bool).  The ability to return an instance of a strict subclass of int is deprecated, and may be removed in a future version of Python.\n"
            stderr=path+b":37"+msg+b"  probe('index-left', lambda: target * item)\n"+path+b":38"+msg+b"  probe('index-root', lambda: str.__mul__(target, item))\n"
            for t,p in refs.items():
                baseline=old_raw["cp"+t+"-"+label]
                assert len(p.stdout)==baseline[1] and hashlib.sha256(p.stdout).hexdigest()==baseline[3]
                assert p.stderr==stderr,(t,p.stderr,stderr)
                print("CP_ORIGINAL_WARNING_PATH",t,path,len(p.stderr),hashlib.sha256(p.stderr).hexdigest(),flush=True)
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
            raise AssertionError(("formerly physical case failed to build",label,artifacts,first.group(0) if first else None))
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
        assert native.returncode==0,("required physical control did not complete",label)
        if label=="root_routes":
            assert not result["cp39"] and not result["cp312"],("old root protocol difference changed",label,result)
        else:
            assert result["cp39"] and result["cp312"],("old verified CP result changed",label,result)
        print("DIAGNOSTIC_CLASS",label,case.get("mode"),result,flush=True)

failed=False
for key,case in cases.items():
    if case["group"]!=GROUP:continue
    try:one(key,case)
    except Exception as exc:
        import traceback
        traceback.print_exc();print("DIAGNOSTIC_INCOMPLETE",key,repr(exc),flush=True);failed=True
assert not failed,"diagnostic incomplete"
print("REPEAT_CANDIDATE_RAW_AND_PHYSICAL_RECEIPTS_NOT_SPEED",GROUP,flush=True)
