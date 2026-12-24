"""Class-cell vs actual post-MIR linked DAG selection; record real old/new boundaries."""
import hashlib,json,os,runpy,shutil,subprocess,sys,tempfile
from pathlib import Path

helper=runpy.run_path(str(Path(__file__).with_name("common.py")))
digest,run,audit,provenance,verify_payload=(helper[k] for k in ("digest","run","audit","provenance","verify_payload"))
ROOTS={"Root","Left","Right","Both"}

def report(p,label):
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return p

def pe_contract(pe,manifest_file,label,names):
    manifest=json.loads(manifest_file.read_bytes())
    assert {m["name"] for m in manifest["modules"]}==names
    assert {s["module_name"] for s in manifest["sources"]}==names
    decoder=Path.cwd()/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    p=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
    assert p.returncode==0,p.stderr[-500:]
    d=json.loads(p.stdout);assert d["sha256"]==digest(pe)
    plans=[];cells=[]
    for m in d["methods"]:
        ins=(m.get("body") or {}).get("instructions",[])
        for i,x in enumerate(ins):
            target=x.get("target",{})
            if target.get("name")=="PrepareSiblingClass":
                names_in=[q["string"] for q in ins[max(0,i-24):i] if isinstance(q.get("string"),str)]
                plans.append((m["method"]["name"],x["offset"],target,names_in))
            if target.get("name") in {"CellNew","CellSet","ClassCellGuard","CellGetFree"}:
                cells.append((m["method"]["name"],x["offset"],target))
    print("ACTUAL_LINK_PLANS",label,plans,flush=True)
    print("ACTUAL_CELL_CALLS",label,cells,flush=True)
    assert len(plans)==len(ROOTS) and all(x[0]=="m0___module_main" for x in plans),(label,plans)
    assert all(any(root in x[3] for x in plans) for root in ROOTS),(label,plans)
    free=[x for x in cells if x[2]["name"]=="CellGetFree"]
    if label in {"new-disjoint","new-combined","new-cross_owner"}:
        assert len(free)==1 and free[0][0].endswith("_defining"),(label,free)
    else:
        assert not free,(label,free)
    print("ACTUAL_PE_LINKED_CELL",label,free,flush=True)

provenance.__globals__["verify_register"]=pe_contract

def verify(label,arm,cli,cp39,sha):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LANG="C.UTF-8",PYTHONHASHSEED="0")
    name=arm+"-"+label
    fixture=Path(__file__).with_name(label+".py")
    data=fixture.read_bytes()
    print("ORIGINAL_GRAPH",name,digest(fixture),flush=True)
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        root=Path(tmp);src=root/"original";src.mkdir();entry=src/"entry.py";dest=src/"out"
        entry.write_bytes(data)
        ambient=root/"ambient";ambient.mkdir()
        refs=[report(run([cp,"-BS",entry],ambient,env),"CP-"+name+"-"+str(cp)) for cp in (cp39,sys.executable)]
        assert all(x.returncode==0 and not x.stderr for x in refs) and refs[0].stdout==refs[1].stdout
        def equal(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
        def semantic(x):return (x.returncode,x.stdout,x.stderr if x.returncode==0 else x.stderr.splitlines()[-1:])
        jit=report(run([cli,"--native","run",entry],ambient,env),name+"-native-JIT")
        print("ACTUAL_JIT",name,equal(jit,refs[0]),equal(jit,refs[1]),flush=True)
        if arm=="new" or label in {"control","dormant"}:
            assert equal(jit,refs[0]) and equal(jit,refs[1]),(name,jit)
        elif label=="active":
            assert jit.returncode==1 and jit.stderr.splitlines()[-1:]==[b"NameError: name '__class__' is not defined"],(name,jit)
        build=report(run([cli,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=900),name+"-native-BUILD")
        assert entry.read_bytes()==data
        if build.returncode:
            raise AssertionError((name,"required real AOT artifact",build))
        receipt=provenance(dest,dest/"entry.dist"/"entry",sha,name,{"__main__"})
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        assert list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print("ACTUAL_ONEFILE",name,json.dumps(receipt,sort_keys=True),flush=True)
        moved=root/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src)
        assert not src.exists() and list(moved.iterdir())==[binary] and binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==receipt["launcher_sha256"]
        scratch=root/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=report(run([binary],ambient,clean),name+"-moved-OneFile")
        if label=="active":
            assert native.returncode==1 and native.stderr.splitlines()[-1:]==[b"NameError: name '__class__' is not defined"],(name,native)
            assert refs[0].stdout==native.stdout+b"active True\n",(name,native,refs[0])
            if arm=="old":
                assert semantic(native)==semantic(jit),(name,jit,native)
            print("ACTUAL_OLD_ACTIVE_CELL_BOUNDARY",name,flush=True)
        else:
            assert equal(native,refs[0]) and equal(native,refs[1]),(name,native)
            assert semantic(native)==semantic(jit),(name,jit,native)
        audit(binary,root,ambient,clean,lambda x:semantic(x)==semantic(native),name)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        print("ACTUAL_DIFFERENTIAL",name,"JIT_EQ_CP39",equal(jit,refs[0]),"JIT_EQ_CP312",equal(jit,refs[1]),"AOT_EQ_CP39",equal(native,refs[0]),"AOT_EQ_CP312",equal(native,refs[1]),flush=True)

if __name__=="__main__":
    cli,cp39,sha,label,arm=sys.argv[1:]
    verify(label,arm,str(Path(cli).resolve()),cp39,sha)
