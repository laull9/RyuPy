"""Exact old canonical-ljust diagnosis: real CP/raw/PIC/ILC/ELF and unchanged existing controls."""
import hashlib,json,os,re,runpy,shutil,sys,tempfile
from pathlib import Path
ROOT=Path.cwd()
H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT=sys.argv[1:]
CLI=str(Path(CLI).resolve())
OUT=Path(OUT); OUT.mkdir()
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONDONTWRITEBYTECODE="1")
shared=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,provenance,payload=(shared[k] for k in ("digest","run","provenance","verify_payload"))
decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"

def triple(p):
    return p.returncode,p.stdout,p.stderr

def raw(label,p):
    for suffix,value in (("stdout",p.stdout),("stderr",p.stderr),("status",str(p.returncode).encode()+b"\n")):
        (OUT/(label+"."+suffix)).write_bytes(value)
    print("LJUST_RAW",label,p.returncode,p.stdout,p.stderr,
          "stdout_B",len(p.stdout),"stderr_B",len(p.stderr),
          "stdout_sha256",hashlib.sha256(p.stdout).hexdigest(),
          "stderr_sha256",hashlib.sha256(p.stderr).hexdigest(),flush=True)
    return p

def records(pe,manifest,label,names):
    q=run([sys.executable,"-B",decoder,pe,"old",label],ROOT,env,timeout=180)
    if q.returncode:
        print("ACTUAL_PE_DECODER_REJECTED",label,q.returncode,q.stderr,flush=True)
        raise AssertionError("actual PE not verified; no alternate decoder")
    data=json.loads(q.stdout)
    assert data["sha256"]==digest(pe)
    literals=[]; calls=[]
    for m in data["methods"]:
        for i in (m.get("body") or {}).get("instructions",[]):
            if i.get("string") in ("ljust","rjust","center"):
                literals.append([m["method"]["name"],i["offset"],i["string"]])
            target=i.get("target",{})
            if target.get("owner","").startswith("RyuPy.Runtime.") and ("Call" in target.get("name","") or
                    target.get("name","") in ("PrepareMethod","GetAttr","CaptureMethodTarget") or
                    target.get("name","").startswith("Register")):
                calls.append([m["method"]["name"],i["offset"],target])
    state=json.loads(manifest.read_bytes())
    rows=state["modules"]
    assert rows and "__main__" in {r["name"] for r in rows},rows
    assert calls,(label,"no actual runtime call sites")
    if label in ("ordinary","binding"):
        assert any(i[2]=="ljust" for i in literals),literals
        assert any(("CallMethod" in i[2]["name"] or i[2]["name"] in ("GetAttr","PrepareMethod","CaptureMethodTarget","CallValue")) for i in calls),calls
    if label=="old_neighbor_controls": assert {i[2] for i in literals}>={"rjust","center"},literals
    (OUT/(label+"-actual-entry-methods.json")).write_text(json.dumps(dict(literals=literals,calls=calls,modules=rows),indent=2))
    print("LJUST_ACTUAL_PE",label,digest(pe),"literals",literals,"calls",calls,"modules",rows,flush=True)

provenance.__globals__["verify_register"]=records

def verify_cp(label,first,second):
    assert first[0]==second[0]==0 and first[2]==second[2]==b"",(label,first,second)
    for r in (first,second):
        rows=r[1].splitlines()
        if label=="ordinary":
            assert len(rows)==65 and all(b" value " in x and b"missing" not in x for x in rows),rows
        elif label=="binding":
            assert len(rows)==54 and all(x.startswith(b"binding ") and b"TypeError" in x or
                x.startswith(b"binding ") and b"OverflowError" in x for x in rows[:-1]),rows
            assert rows[-1]==b"metadata True True ljust True ljust True",rows[-1]
        elif label=="old_neighbor_controls":
            assert len(rows)==4 and all(b" value " in x for x in rows),rows
        elif label=="cp_only_protocol":
            assert len(rows)==11 and rows[0].startswith(b"cp-only-index value") and rows[-1]==b"cp-only-shadow instance override abc  ",rows
    print("LJUST_CP_VERSION_RAW_EQUAL",label,first==second,flush=True)
    if label in ("ordinary","original_strings","old_neighbor_controls"):
        assert first==second,(label,"unexpected CP version split")

def verify_old(label,result,oracles):
    status,out,err=result
    assert status==0 and err==b"",(label,result)
    rows=out.splitlines()
    if label=="ordinary":
        assert len(rows)==65 and all(b" missing AttributeError " in x and b"ljust" in x for x in rows),rows
    elif label=="binding":
        assert len(rows)==54,rows
        expected_early={
            b"binding invoke_direct:keyword-width TypeError 'str'.ljust() got an unexpected keyword argument 'width'",
            b"binding invoke_direct:keyword-fill TypeError 'str'.ljust() got an unexpected keyword argument 'fillchar'",
            b"binding invoke_direct:bad-keyword-first TypeError 'str'.ljust() got an unexpected keyword argument 'nope'",
        }
        early=[x for x in rows if x in expected_early]
        missing=[x for x in rows if x not in expected_early]
        assert len(early)==3 and set(early)==expected_early,rows
        assert len(missing)==51 and all(b"AttributeError" in x and b"ljust" in x for x in missing),rows
        assert hashlib.sha256(out).hexdigest()=="5258817fa21cc32a69d6229d8308ab760efd62c9efd2503dc86a5178d9c61ae6",rows
    elif label=="old_neighbor_controls":
        assert len(rows)==4 and all(b" missing AttributeError " in x for x in rows),rows
    elif label=="original_strings":
        assert result==oracles[0]==oracles[1],(label,result,oracles)
    else: raise AssertionError(label)
    print("LJUST_OLD_CP_MATCH",label,result==oracles[0],result==oracles[1],
          "actual_missing_boundary" if label!="original_strings" else "unchanged_control",flush=True)

def physical(work,label,fixture,oracles,ambient):
    source=work/(label+"-source");source.mkdir()
    entry=source/"entry.py";shutil.copyfile(fixture,entry)
    assert entry.read_bytes()==fixture.read_bytes()
    print("LJUST_SOURCE",label,digest(entry),flush=True)
    runs=[]
    for pic in ("0","1"):
        r=raw(label+"-jit-pic"+pic,run([CLI,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=300))
        verify_old(label,triple(r),oracles)
        runs.append(triple(r))
    assert runs[0]==runs[1],(label,"PIC mismatch")
    dest=source/"out"
    build=raw(label+"-build",run([CLI,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=1000))
    assert build.returncode==0,(label,"unexpected AOT infrastructure or static boundary",build.stderr)
    assert entry.read_bytes()==fixture.read_bytes()
    dist=dest/"entry.dist";bundle=dest/"entry.onefile"
    proof=provenance(dest,dist/"entry",RUNTIME_SHA,label,None)
    assert list(bundle.iterdir())==[bundle/"entry"]
    proof.update(payload(dist,bundle/"entry",source/"replay",env))
    print("LJUST_ACTUAL_ILC_ONEFILE",label,json.dumps(proof,sort_keys=True),flush=True)
    move=work/(label+" 新位置");move.mkdir()
    binary=(bundle/"entry").rename(move/"entry")
    shutil.rmtree(source)
    assert not source.exists() and list(move.iterdir())==[binary]
    assert binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==proof["launcher_sha256"]
    scratch=work/(label+"-extract");scratch.mkdir()
    clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",
               PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
    moved=raw(label+"-moved",run([binary],ambient,clean,timeout=300))
    verify_old(label,triple(moved),oracles)
    assert triple(moved)==runs[0],(label,"moved/raw discrepancy")
    trace=work/(label+"-loader");trace.mkdir()
    replay=raw(label+"-moved-audit",run([binary],ambient,
          dict(clean,LD_DEBUG="files",LD_DEBUG_OUTPUT=str(trace/"open")),timeout=300))
    assert triple(replay)==triple(moved)
    logs=sorted(trace.glob("open.*"));data=b"".join(p.read_bytes() for p in logs)
    assert data.count(b"transferring control:")==2
    for token in (b"libpython",b"ryupy.cpython",b"libcoreclr",b"libhostfxr",b"libhostpolicy",b"libryupy_cpython"):
        assert token not in data.lower()
    print("LJUST_ACTUAL_LOADER",label,len(logs),hashlib.sha256(data).hexdigest(),flush=True)
    assert not list(scratch.iterdir()) and list(move.iterdir())==[binary]

fixtures={n:H/(n+".py") for n in ("ordinary","binding","old_neighbor_controls","cp_only_protocol")}
fixtures["original_strings"]=ROOT/"tests/benchmarks/strings.py"
with tempfile.TemporaryDirectory(prefix="ljust-old-",dir=os.environ["RUNNER_TEMP"]) as tmp:
    work=Path(tmp);ambient=work/"ambient";ambient.mkdir()
    results={}
    for label,fixture in fixtures.items():
        print("LJUST_PIN",label,digest(fixture),flush=True)
        results[label]=tuple(triple(raw(label+"-cp"+tag,run([exe,"-IBS",fixture],ambient,env,timeout=300)))
                             for tag,exe in (("39",CP39),("312",CP312)))
        verify_cp(label,*results[label])
    # No native new callback/subclass dispatch is promised. Independent old managed tests verify existing admitted protocols.
    print("LJUST_CP_ONLY_SUBCLASS_AND_INDEX_NO_NATIVE_AUTHORITY",flush=True)
    for label in ("ordinary","binding","old_neighbor_controls","original_strings"):
        physical(work,label,fixtures[label],results[label],ambient)
print("LJUST_BASELINE_DIAGNOSTIC_ONLY_FIXED20_UNCHANGED",flush=True)
