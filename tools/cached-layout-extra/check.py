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
    plans=[];registrations=[];layouts=[]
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
            if op in {"MakeClass","FinalizeOrdinaryClass","FinalizeReflectedOrdinaryClass","SetClassAttr","GetAttr","ImportModule","ImportAttr","PublishLinkedClass","RequireLinkedClass","CaptureLinkedNamespaceValue","CaptureLinkedDescriptor","PrepareSiblingClass"} or "Cached" in op or "SlotLayout" in op or "Dictionary" in op or "Linked" in op:
                strings=[q["string"] for q in ins[max(0,i-12):i] if isinstance(q.get("string"),str)]
                layouts.append((m["method"]["name"],x["offset"],t,strings))
    print("ACTUAL_CLASS_PLANS",label,plans,flush=True)
    print("ACTUAL_REGISTRATION",label,registrations,flush=True)
    print("ACTUAL_LAYOUT_CALLS",label,layouts,flush=True)
    arm,key=label.split("-",1)
    if arm=="new" and key in {"cache_entry_dag","cache_hard_dag","cache_reverse","independent","mixed_plain","parent_pollution","rebind","late_protocol"}:
        live=[p for p in plans if p[3].startswith("@linked:@live:")]
        assert len(live)==4,(label,plans)
        module="__main__" if key=="cache_entry_dag" else "shapes"
        assert all(p[3].startswith("@linked:@live:"+module+"#") for p in live),(label,live)
        desc=[p for p in layouts if p[2]["name"]=="CaptureLinkedDescriptor" and p[2]["signature_hex"]=="00031c1c0e02"]
        assert len(desc)==(2 if key=="independent" else 1),(label,desc)
        assert not any(p[2]["name"]=="RegisterInstanceSourceLocated" for p in registrations),(label,registrations)
    if key in {"mixed_reflected","homonym_owner"}:
        live=[p for p in plans if p[3].startswith("@linked:@live:")]
        wanted={"mixed_reflected":{"@linked:@live:storage_a#Cached","@linked:@live:storage_b#Reflected","@linked:@live:join#Join,storage_a#Cached,storage_b#Reflected"},
                "homonym_owner":{"@linked:@live:source_root#Root","@linked:@live:source_a#Arm,source_root#Root","@linked:@live:source_b#Peer,source_root#Root","@linked:@live:source_join#Join,source_a#Arm,source_b#Peer"}}[key]
        assert {p[3] for p in live}==wanted,(label,live,wanted)
        if key=="mixed_reflected":
            assert any(p[2]["name"]=="FinalizeReflectedOrdinaryClass" for p in layouts),(label,layouts)
        assert any(p[2]["name"]=="CaptureLinkedDescriptor" and p[2]["signature_hex"]=="00031c1c0e02" for p in layouts),(label,layouts)
    if arm=="new" and key in {"cache_root","cache_single","descriptor_root"}:
        assert not plans,(label,plans)
provenance.__globals__["verify_register"]=verify_register

def check(arm,key,cli,cp39,sha):
    case=CASES[key];label=arm+"-"+key
    if key=="reflected_control":
        graph=runpy.run_path(str(Path.cwd()/"tests/aot/ordinary_mi/reflected_dag_dictionary_controls.py"))["graph"]("leftfirst")
        case["files"]={k+".py":v for k,v in graph.items()}
    expectation="extra-boundary"
    print("EXPECTATION",label,expectation,flush=True)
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
        assert all(p.returncode==0 and not p.stderr for p in refs) and refs[0].stdout==refs[1].stdout,(label,refs)
        flags=["--native",*case.get("flags",[])]
        jit=report(run([cli,*flags,"run",entry],ambient,env),label+"-native-JIT")
        print("ACTUAL_JIT_MATCH",label,eq(jit,refs[0]),eq(jit,refs[1]),flush=True)
        if expectation in {"pass","pollution","late","extra-boundary"}:
            if key=="reflected_control":
                # This older explicit AOT layout is independent of the JIT legacy reflection boundary.
                print("REFLECTED_JIT_BOUNDARY",label,flush=True)
            elif not eq(jit,refs[0]):
                raise AssertionError((label,"JIT differs",jit))
        build=report(run([cli,*flags,"build",entry,"--onefile","-o",dest],ambient,env,timeout=900),label+"-native-BUILD")
        assert all((src/name).read_bytes()==data.encode() for name,data in case["files"].items())
        if build.returncode:
            assert build.returncode==1 and not list(dest.rglob("entry.dll")) and not list(dest.rglob("*.ilc.rsp")) and not list(dest.rglob("entry.onefile/entry")),(label,build)
            print("ACTUAL_STATIC",label,"NO_PE_NO_ILC_NO_LAUNCHER",flush=True)
            assert expectation in {"static","boundary","diagnostic"} and b"[E0100]" in build.stderr,(label,build)
            return
        assert expectation!="static",(label,"unexpected emitted artifact")
        receipt=provenance(dest,dest/"entry.dist"/"entry",sha,label,names)
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        assert list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print("ACTUAL_ONEFILE",label,json.dumps(receipt,sort_keys=True),flush=True)
        moved=root/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry");shutil.rmtree(src)
        assert not src.exists() and list(moved.iterdir())==[binary] and binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==receipt["launcher_sha256"]
        scratch=root/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=report(run([binary],ambient,clean),label+"-moved-OneFile")
        print("ACTUAL_DIFFERENTIAL",label,"DUAL_CP_BYTE_EXIT_MATCH",eq(native,refs[0]) and eq(native,refs[1]),"SAME_JIT_SEMANTIC",semantic(native)==semantic(jit),flush=True)
        audit(binary,root,ambient,clean,lambda x:semantic(x)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        if expectation=="pass":
            assert eq(native,refs[0]) and eq(native,refs[1]),(label,native)
        elif expectation=="pollution":
            lines=native.stdout.splitlines()
            assert native.returncode==0 and not native.stderr and lines[-10:-2]==[b"guarded"]*8 and lines[-2]==b"write guarded" and lines[-1].startswith(b"restored True True True"),(label,native)
            print("ACTUAL_CONSERVATIVE_PROTOCOL_GUARD",label,"NOT_CP_EQUAL",flush=True)
        elif expectation=="late":
            assert native.returncode==0 and not native.stderr and native.stdout==b"slot refused\nlate refused\nunchanged True\n",(label,native)
            print("ACTUAL_CONSERVATIVE_PROTOCOL_GUARD",label,"NOT_CP_EQUAL",flush=True)
        elif expectation=="extra-boundary":
            prefix={"mixed_reflected":b"before ['cached'] 7 True\n","homonym_owner":b"before ['root'] ['decoy'] True\n"}[key] if arm=="new" else b""
            assert native.returncode==1 and native.stdout==prefix and b"linked diamond requires exact committed classes" in native.stderr,(label,native)
            if arm=="new":
                location={"mixed_reflected":b'File "join.py", line 3',"homonym_owner":b'File "source_join.py", line 3'}[key]
                assert location in native.stderr,(label,native)
            print("ACTUAL_SOURCE_OR_LAYOUT_BOUNDARY",label,"NOT_CP_EQUAL",flush=True)
        elif expectation=="boundary":
            assert native.returncode==1 and b"NotImplementedError:" in native.stderr,(label,native)
        elif expectation!="diagnostic":
            raise AssertionError((label,expectation))

if __name__=="__main__":
    cli,cp39,sha,arm,key=sys.argv[1:]
    check(arm,key,str(Path(cli).resolve()),cp39,sha)
