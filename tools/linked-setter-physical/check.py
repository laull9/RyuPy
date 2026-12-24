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
    plans=[];registrations=[];layouts=[];receipts=[]
    for m in d["methods"]:
        ins=(m.get("body") or {}).get("instructions",[])
        for i,x in enumerate(ins):
            t=x.get("target",{});op=t.get("name","")
            if op in ("PublishLinkedSetterHelper","ConstructLinkedSetterValue"):
                sig={"PublishLinkedSetterHelper":"0003011c0e0e","ConstructLinkedSetterValue":"00031c1c0e0e"}[op]
                assert t["owner"]=="RyuPy.Runtime.PyOps" and t["signature_hex"]==sig,(label,t)
                strings=[q["string"] for q in ins[max(0,i-6):i] if isinstance(q.get("string"),str)]
                receipts.append((m["method"]["name"],x["offset"],op,strings[-2:],t["signature_hex"]))
            if op=="PrepareSiblingClass":
                strings=[q["string"] for q in ins[max(0,i-32):i] if isinstance(q.get("string"),str)]
                assert strings,(label,m,x)
                plans.append((m["method"]["name"],x["offset"],t,strings[-1]))
            if op.startswith("Register") and "PyModules" in t.get("owner",""):
                strings=[q["string"] for q in ins[max(0,i-64):i] if isinstance(q.get("string"),str)]
                registrations.append((m["method"]["name"],x["offset"],t,strings))
            if op in {"MakeClass","PrepareOrdinaryMiClass","FinalizeOrdinaryClass","FinalizeReflectedOrdinaryClass","ClassNamespaceGet","LexicalNamespaceGet","SetClassAttr","SetAttr","GetAttr","GetItem","SetItem","DelItem","CallValue","CallMethod0","PrepareMethod","ImportModule","ImportAttr","PublishLinkedClass","RequireLinkedClass","CaptureLinkedNamespaceValue","CaptureLinkedDescriptor","PrepareSiblingClass"} or "Cached" in op or "SlotLayout" in op or "Dictionary" in op or "Linked" in op:
                strings=[q["string"] for q in ins[max(0,i-12):i] if isinstance(q.get("string"),str)]
                layouts.append((m["method"]["name"],x["offset"],t,strings))
    print("ACTUAL_CLASS_PLANS",label,plans,flush=True)
    print("ACTUAL_REGISTRATION",label,registrations,flush=True)
    print("ACTUAL_LAYOUT_CALLS",label,layouts,flush=True)
    print("ACTUAL_SETTER_ABI",label,receipts,flush=True)
    expected=case["expect"]
    if expected in ("new_positive","late_boundary","runtime_refusal","layout_refusal","prior_retry_guard"):
        pub=[x for x in receipts if x[2]=="PublishLinkedSetterHelper"]
        constructors=[x for x in receipts if x[2]=="ConstructLinkedSetterValue"]
        assert len(pub)==1 and len(constructors)==2,(label,receipts)
        assert all(x[0]==pub[0][0] and x[1]>pub[0][1] and x[3]==pub[0][3] for x in constructors),(label,receipts)
        assert any(p[3].startswith("@linked:@live:") for p in plans),(label,plans)
        if key=="multi_receiver_capture":
            actual=[]
            for ctor in constructors:
                prior=[p for p in plans if p[0]==ctor[0] and p[1]<ctor[1]]
                assert prior,(label,ctor)
                actual.append(max(prior,key=lambda p:p[1])[3])
            assert actual==["@linked:@live:shapes#Root","@linked:@live:shapes#Left,shapes#Root"],(label,actual)
            print("ACTUAL_TWO_RECEIVER_ORDINALS",label,actual,flush=True)
    elif expected=="old_positive":
        assert not receipts,(label,receipts)
    if expected=="prior_retry_guard":
        assert len([r for r in registrations if r[2]["name"]=="RegisterCallableRetrySourceLocated" and r[3][-4:]==["shapes","","shapes.py",""]])==1,(label,registrations)
provenance.__globals__["verify_register"]=verify_register

def check(arm,key,cli,cp39,sha):
    case=CASES[key];label=arm+"-"+key
    print("ACTUAL_SETTER_MIXED",label,case["expect"],flush=True)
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
        build=report(run([cli,*flags,"build",entry,"--onefile","-o",dest],ambient,env,timeout=900),label+"-native-BUILD")
        assert all((src/name).read_bytes()==data.encode() for name,data in case["files"].items())
        expected=case["expect"]
        if expected in ("new_positive","old_positive"):
            assert all(eq(jit,p) for p in refs),(label,"JIT difference",jit,refs)
        if build.returncode:
            assert expected in ("static_refusal","layout_refusal"),(label,"unexpected static refusal",build)
            assert b"E0100" in build.stderr,(label,build)
            assert build.returncode==1 and not list(dest.rglob("entry.dll")) and not list(dest.rglob("*.ilc.rsp")) and not list(dest.rglob("entry.onefile/entry")),(label,build)
            print("ACTUAL_STATIC",label,"NO_PE_NO_ILC_NO_LAUNCHER",flush=True)
            return
        if expected=="static_refusal":
            raise AssertionError((label,"old unsupported graph unexpectedly compiled"))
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
        if expected in ("new_positive","old_positive"):
            assert all(eq(native,p) for p in refs),(label,"moved difference",native,refs)
        elif expected=="late_boundary":
            assert (native.returncode,native.stdout,native.stderr)==(0,case["late_expected"].encode(),b""),(label,native)
            assert native.stdout!=refs[0].stdout,(label,"explicit non-CP protocol boundary")
        elif expected=="runtime_refusal":
            assert native.returncode==1 and b"linked setter helper requires" in native.stderr,(label,native)
            assert case["marker"].encode() in native.stdout and b"UNSUPPORTED_INIT_EXECUTED" not in native.stdout,(label,"real effect before receipt refusal",native)
        elif expected=="prior_retry_guard":
            assert (native.returncode,native.stdout,native.stderr)==(1,b"old generation failed\n",b"NotImplementedError: retry of a failed static module with unproven callable ownership requires independent execution state\n"),(label,native)
            assert semantic(native)==semantic(jit) and native.stdout!=refs[0].stdout,(label,"upstream guard, not helper stale receipt")
        elif expected=="layout_refusal":
            assert native.returncode==1 and b"NotImplementedError" in native.stderr,(label,native)
        audit(binary,root,ambient,clean,lambda x:semantic(x)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]

if __name__=="__main__":
    cli,cp39,sha,arm,key=sys.argv[1:]
    check(arm,key,str(Path(cli).resolve()),cp39,sha)
