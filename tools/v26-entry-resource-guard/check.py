"""Exact product A/B, real source identities, JIT and relocated NativeAOT receipts."""
import json,os,runpy,shutil,subprocess,sys,tempfile
from pathlib import Path
H=Path(__file__).parent
CASES=json.loads((H/"cases.json").read_text())
helper=runpy.run_path(str(H/"common.py"))
digest,run,audit,provenance,verify_payload=(helper[key] for key in ("digest","run","audit","provenance","verify_payload"))

def report(p,label):
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return p

def expected_modules(files):
    names=set()
    for name in files:
        if name=="entry.py": names.add("__main__")
        elif name.endswith("/__init__.py"): names.add(name[:-12].replace("/","."))
        elif name.endswith(".py"): names.add(name[:-3].replace("/","."))
    return names

def verify_register(pe,manifest_file,label,names):
    arm,key=label.split("-",1);case=CASES[key]
    manifest=json.loads(manifest_file.read_bytes())
    rows={m["name"]:m for m in manifest["modules"]}
    assert set(rows)==names and {s["module_name"] for s in manifest["sources"]}==names,(label,rows,names)
    print("ACTUAL_MODULE_ROWS",label,{n:(r["environment_reason"],r["getter"],r["setter"],r["init"]) for n,r in rows.items()},flush=True)
    decoder=Path.cwd()/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    p=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
    assert p.returncode==0,p.stderr[-500:]
    d=json.loads(p.stdout);assert d["sha256"]==digest(pe)
    plans=[];registrations=[];flows=[]
    for m in d["methods"]:
        ins=(m.get("body") or {}).get("instructions",[])
        for i,x in enumerate(ins):
            t=x.get("target",{});op=t.get("name","")
            if op=="PrepareSiblingClass":
                strings=[q["string"] for q in ins[max(0,i-32):i] if isinstance(q.get("string"),str)]
                assert strings,(label,m,x)
                plans.append((m["method"]["name"],x["offset"],t,strings[-1]))
            if op.startswith("Register") and "PyModules" in t.get("owner",""):
                strings=[q["string"] for q in ins[max(0,i-64):i] if isinstance(q.get("string"),str)]
                registrations.append((m["method"]["name"],x["offset"],t,strings))
            if op in {"ReadLinkedPackageMember","ImportPackageFlowStar","ImportFlowStar","ImportHiddenFlowStar","ImportAnnotationFlowStar","RecordFlowStar"}:
                flows.append((m["method"]["name"],x["offset"],t))
    print("ACTUAL_ENTRY_CLASS_PLANS",label,plans,flush=True)
    print("ACTUAL_REGISTRATION",label,registrations,flush=True)
    print("ACTUAL_FLOW",label,flows,flush=True)
    assert key=="resource_cold",(label,"unexpected native PE for missing resource guard")
    live=[row for row in plans if row[3].startswith("@linked:@live:")]
    assert {row[3].split(",",1)[0] for row in live}=={"@linked:@live:typesrc#Root","@linked:@live:typesrc#Peer","@linked:@live:join#Both"},(label,live)
    assert len(live)==3 and not any(row[0]=="m0___module_main" for row in live),(label,live)
    assert any(row[2]["name"]=="ReadLinkedPackageMember" for row in flows),(label,flows)
    assert not any(row[2]["name"]=="RegisterInstanceSourceLocated" for row in registrations),(label,registrations)
provenance.__globals__["verify_register"]=verify_register

def check(arm,key,cli,cp39,sha):
    case=CASES[key];label=arm+"-"+key
    expected=case["expect"][int(arm=="new")]
    print("EXPECTATION",label,expected,flush=True)
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LANG="C.UTF-8",PYTHONHASHSEED="0")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root=Path(temp);src=root/"original";src.mkdir();entry=src/"entry.py";dest=src/"out"
        for name,data in sorted(case["files"].items()):
            path=src/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(data,encoding="utf-8",newline="\n")
            print("FIXTURE_SHA",label,name,digest(path),flush=True)
        if case.get("hardlink"):
            os.link(entry,src/"alias.py")
            assert entry.stat().st_ino==(src/"alias.py").stat().st_ino and entry.stat().st_nlink==2
            print("ACTUAL_HARDLINK",label,entry.stat().st_nlink,flush=True)
        names=expected_modules(case["files"])
        ambient=root/"ambient";ambient.mkdir()
        refs=[report(run([cp,"-BS",entry],ambient,env),"CP-"+label+"-"+str(cp)) for cp in (cp39,sys.executable)]
        def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
        def semantic(x):return (x.returncode,x.stdout,x.stderr if x.returncode==0 else x.stderr.splitlines()[-1:])
        if key=="duplicate":
            assert all(p.returncode!=0 for p in refs),(label,refs)
        else:
            assert all(p.returncode==0 and not p.stderr for p in refs) and refs[0].stdout==refs[1].stdout,(label,refs)
        flags=["--native",*case.get("flags",[])]
        jit=report(run([cli,*flags,"run",entry],ambient,env),label+"-native-JIT")
        print("ACTUAL_JIT_MATCH",label,eq(jit,refs[0]),eq(jit,refs[1]),flush=True)
        resources=root/"resources.json"
        resources.write_text(json.dumps({"schema_version":1,"modules":[{"module":n,"files":[]} for n in case["resources"]]}))
        print("ACTUAL_RESOURCE_REQUEST",label,resources.read_text(),flush=True)
        build=report(run([cli,*flags,"build",entry,"--onefile","-o",dest,"--resources",resources],ambient,env,timeout=900),label+"-native-BUILD")
        assert all((src/name).read_bytes()==data.encode() for name,data in case["files"].items())
        if build.returncode:
            assert expected in {"static","diagnostic"} and build.returncode==1 and not list(dest.rglob("entry.dll")) and not list(dest.rglob("*.ilc.rsp")) and not list(dest.rglob("entry.onefile/entry")),(label,expected,build)
            if case.get("resource_missing"):
                assert b"E0100" in build.stderr and b"grove" in build.stderr and b"ExecutableRelative" in build.stderr,(label,build)
                print("ACTUAL_MISSING_RESOURCE_GUARD",label,flush=True)
            print("ACTUAL_STATIC",label,"NO_PE_NO_ILC_NO_LAUNCHER",flush=True)
            return
        assert expected in {"pass","diagnostic"},(label,expected,build)
        receipt=provenance(dest,dest/"entry.dist"/"entry",sha,label,names)
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        assert list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print("ACTUAL_ONEFILE",label,json.dumps(receipt,sort_keys=True),flush=True)
        moved=root/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry");shutil.rmtree(src);resources.unlink()
        assert not src.exists() and list(moved.iterdir())==[binary] and binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==receipt["launcher_sha256"]
        scratch=root/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=report(run([binary],ambient,clean),label+"-moved-OneFile")
        assert eq(native,refs[0]) and eq(native,refs[1]),(label,native,jit)
        audit(binary,root,ambient,clean,lambda x:semantic(x)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        print("ACTUAL_DIFFERENTIAL",label,"DUAL_CP_BYTE_EXIT_MATCH True","JIT_MATCH",eq(jit,refs[0]),flush=True)
if __name__=="__main__":
    cli,cp39,sha,arm,key=sys.argv[1:]
    check(arm,key,str(Path(cli).resolve()),cp39,sha)
