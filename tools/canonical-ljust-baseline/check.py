"""Exact canonical-ljust candidate scope: real CP/raw/PIC/ILC/ELF and unchanged existing controls."""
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
old_runtime_abi=provenance.__globals__["verify_runtime_abi"]

def runtime_abi(pe,label):
    old_runtime_abi(pe,label)
    reader=ROOT/"tests/validation/source_provenance/ci/pe_metadata.py"
    assert digest(reader)=="a43bf4bb9e89ceb169b89a67c8817e8cf2312429cb251a0f36f1b9da8f469bc3"
    from contextlib import redirect_stdout
    import io
    saved=sys.argv[:];sys.argv=[str(reader),str(pe)]
    try:
        with redirect_stdout(io.StringIO()):
            meta=runpy.run_path(str(reader))
    finally:
        sys.argv=saved
    tables,string,signature=meta["tables"],meta["string"],meta["signature"]
    expected={"Invoke":"00030e0e1d1c1d0e","Measure":"0003080e0e0a","GuardForeign":"0001011c"}
    defs={}
    for i,row in enumerate(tables[2]):
        if string(row[1])!="PyTextLJust" or string(row[2])!="RyuPy.Runtime":continue
        end=tables[2][i+1][5] if i+1<len(tables[2]) else len(tables[6])+1
        for r in tables[6][row[5]-1:end-1]:
            name=string(r[3])
            if name in expected:
                assert name not in defs and r[2]&0x10
                defs[name]=signature(r[4])
    assert defs==expected,(label,defs)
    print("LJUST_ACTUAL_INTERNAL_METHODDEFS",label,digest(pe),defs,flush=True)

provenance.__globals__["verify_runtime_abi"]=runtime_abi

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
    pinned={
        "ordinary":("7b14ffe9b33f141ab70affca9cef84a7ecf0f6b80ffe6f8719801e090c358639",)*2,
        "binding":("4399f0afebc345ac55aa74a86501f8e66d6bce21d6f5c0b364283bc3edeecfa9","91ab25ede0b869b7d946043a83952dfa851ee2911441c2aaf7c96dcaacf4a0df"),
        "old_neighbor_controls":("d8416e7d98d57b87403b811fd2a1818a6b7fdce0a4f5d0287aea90a62e10bdf3",)*2,
        "cp_only_protocol":("4a696ce9f824f6ed36f30159759a4bbb4f6bdb91e458633689be794b145dda88",)*2,
        "original_strings":("e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328",)*2,
    }
    assert tuple(hashlib.sha256(r[1]).hexdigest() for r in (first,second))==pinned[label],(label,"original frozen oracle changed")
    print("LJUST_CP_VERSION_RAW_EQUAL",label,first==second,flush=True)
    if label in ("ordinary","original_strings","old_neighbor_controls"):
        assert first==second,(label,"unexpected CP version split")

def verify_candidate(label,result,oracles):
    status,out,err=result
    assert status==0 and err==b"",(label,result)
    if label in ("ordinary","original_strings"):
        assert result==oracles[0]==oracles[1],(label,result,oracles)
    elif label=="binding":
        # The original 3.9/3.12 raw split is three float messages. Preserve 3.9, not a false equality.
        assert result==oracles[1] and result!=oracles[0],(label,result,oracles)
        assert len(out.splitlines())==54
        diff=[(a,b) for a,b in zip(oracles[0][1].splitlines(),out.splitlines()) if a!=b]
        assert len(diff)==3 and all(b":float TypeError " in a and b":float TypeError " in b for a,b in diff),diff
        print("LJUST_EXACT_CP39_FLOAT_VERSION_SPLIT",diff,flush=True)
    elif label=="old_neighbor_controls":
        rows=out.splitlines()
        assert len(rows)==4 and all(b" missing AttributeError " in x for x in rows),rows
        assert hashlib.sha256(out).hexdigest()=="6c9fd53dc9ef6194879578224ba4874ca71eb484b09764831f8abbdd76429a86",out
    else: raise AssertionError(label)
    print("LJUST_CANDIDATE_CP_MATCH",label,result==oracles[0],result==oracles[1],
          "old_missing_boundary" if label=="old_neighbor_controls" else "canonical_scope",flush=True)

def physical(work,label,fixture,oracles,ambient):
    source=work/(label+"-source");source.mkdir()
    entry=source/"entry.py";shutil.copyfile(fixture,entry)
    assert entry.read_bytes()==fixture.read_bytes()
    print("LJUST_SOURCE",label,digest(entry),flush=True)
    runs=[]
    for pic in ("0","1"):
        r=raw(label+"-jit-pic"+pic,run([CLI,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=300))
        verify_candidate(label,triple(r),oracles)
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
    verify_candidate(label,triple(moved),oracles)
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
print("LJUST_CANDIDATE_SCOPE_ONLY_FIXED20_UNCHANGED",flush=True)
