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
    plans=[];registrations=[];layouts=[];captures=[];old_setter=[];descriptor_flags={}
    for m in d["methods"]:
        ins=(m.get("body") or {}).get("instructions",[])
        for i,x in enumerate(ins):
            t=x.get("target",{});op=t.get("name","")
            if op=="CaptureLinkedDescriptor":
                assert t["owner"]=="RyuPy.Runtime.PyOps" and t["signature_hex"]=="00031c1c0e02",(label,t)
                assert i>0 and ins[i-1]["opcode"] in ("0x16","0x17"),(label,ins[max(0,i-5):i+1])
                descriptor_flags[(m["method"]["name"],x["offset"])]=ins[i-1]["opcode"]=="0x17"
            if op=="CaptureLinkedPropertySetter":
                assert t["owner"]=="RyuPy.Runtime.PyOps" and t["signature_hex"]=="00021c1c0e",(label,t)
                strings=[q["string"] for q in ins[max(0,i-6):i] if isinstance(q.get("string"),str)]
                captures.append((m["method"]["name"],x["offset"],strings[-1] if strings else None,t))
            if op in {"PublishLinkedSetterHelper","ConstructLinkedSetterValue"}:
                old_setter.append((m["method"]["name"],x["offset"],op))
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
    print("ACTUAL_PROPERTY_ABI",label,captures,flush=True)
    expected=case["expect"]
    if expected in ("new_positive","wrong_raw","new_combo","combo_wrong_raw","canonical_shadow_guard","canonical_mixed_shadow_guard","combo_reflected_guard"):
        assert len(captures)==case["updates"],(label,captures)
        owner=None
        for m,offset,raw,t in captures:
            assert raw==case["key"],(label,t,raw)
            previous=[p for p in plans if p[0]==m and p[1]<offset]
            assert previous,(label,m,offset)
            plan=max(previous,key=lambda p:p[1])
            assert plan[3].startswith("@linked:@live:") and plan[3].split(",",1)[0].endswith("#Root"),(label,plan)
            assert owner is None or owner==plan,(label,captures,plans)
            owner=plan
            prior=[p for p in layouts if p[0]==m and plan[1]<p[1]<offset and p[2]["name"]=="CaptureLinkedDescriptor"]
            assert prior,(label,captures,layouts)
            later=[p for p in layouts if p[0]==m and p[1]>offset]
            apply=next(p for p in later if p[2]["name"]=="CallValue")
            store=next(p for p in later if p[1]>apply[1] and p[2]["name"]=="SetAttr")
            assert store[3] and store[3][-1]==case["key"],(label,store)
            print("ACTUAL_PROPERTY_CALL_STORE",label,m,plan[3],offset,apply[1],store[1],flush=True)
        raw_aliases=[p for p in layouts if p[0]==owner[0] and p[1]>owner[1] and p[2]["name"]=="ClassNamespaceGet"]
        assert len(raw_aliases)==case["aliases"],(label,raw_aliases)
        if expected in ("new_combo","combo_wrong_raw","canonical_shadow_guard","canonical_mixed_shadow_guard","combo_reflected_guard"):
            assert [x[2] for x in old_setter].count("PublishLinkedSetterHelper")==bool(case["helper"]) and [x[2] for x in old_setter].count("ConstructLinkedSetterValue")==case["helper"],(label,old_setter)
            owner_method,owner_offset=owner[0],owner[1]
            finish=next(z[1] for z in layouts if z[0]==owner_method and z[1]>owner_offset and z[2]["name"]=="FinalizeOrdinaryClass")
            own=[z for z in layouts if z[0]==owner_method and owner_offset<z[1]<finish]
            sequence=[]
            for i,z in enumerate(own):
                op=z[2]["name"]
                if op=="CaptureLinkedDescriptor":
                    kind="cache" if descriptor_flags[(z[0],z[1])] else "property"
                elif op=="CaptureLinkedPropertySetter": kind="update"
                elif op=="ConstructLinkedSetterValue": kind="helper"
                elif op=="ClassNamespaceGet": kind="raw"
                else: continue
                store=next(q for q in own[i+1:] if q[2]["name"]=="SetAttr")
                assert store[3],(label,z,store)
                sequence.append(kind+":"+store[3][-1])
                if kind in ("property","cache","update"):
                    call=next(q for q in own[i+1:] if q[2]["name"]=="CallValue")
                    assert z[1]<call[1]<store[1],(label,z,call,store)
            assert sequence==case["sequence"],(label,sequence,case["sequence"])
            print("ACTUAL_COMBINED_CIL_ORDER",label,owner_method,owner[3],sequence,flush=True)
        else: assert not old_setter,(label,old_setter)
    else:
        assert not captures,(label,captures)
        if expected=="old_mixed":
            assert [x[2] for x in old_setter].count("PublishLinkedSetterHelper")==1 and [x[2] for x in old_setter].count("ConstructLinkedSetterValue")==2,(label,old_setter)
        else: assert not old_setter,(label,old_setter)

provenance.__globals__["verify_register"]=verify_register

def check(arm,key,cli,cp39,sha):
    case=CASES[key];label=arm+"-"+key
    if arm=="old": case["expect"]="static_refusal"
    print("ACTUAL_PROPERTY_UPDATER",label,case["expect"],flush=True)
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
        if expected in ("new_positive","old_positive","old_mixed","old_cache","new_combo"):
            assert all(eq(jit,p) for p in refs),(label,"unexpected JIT difference",jit,refs)
        if case.get("require_jit_match"): assert all(eq(jit,p) for p in refs),(label,jit,refs)
        if build.returncode:
            assert expected in ("static_refusal","canonical_shadow_guard") and b"E0100" in build.stderr,(label,"unexpected static refusal",build)
            assert build.returncode==1 and not list(dest.rglob("entry.dll")) and not list(dest.rglob("*.ilc.rsp")) and not list(dest.rglob("entry.onefile/entry")),(label,build)
            print("ACTUAL_STATIC",label,"NO_PE_NO_ILC_NO_LAUNCHER",flush=True)
            return
        if expected=="static_refusal":
            raise AssertionError((label,"old static guard unexpectedly produced a candidate",build))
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
        if expected in ("combo_wrong_raw","canonical_shadow_guard","canonical_mixed_shadow_guard","combo_reflected_guard"):
            audit(binary,root,ambient,clean,lambda x:semantic(x)==semantic(native),label)
        if expected in ("new_positive","old_positive","old_mixed","old_cache","new_combo"):
            assert all(eq(native,p) for p in refs),(label,native,refs)
        elif expected=="wrong_raw":
            assert native.returncode==1 and native.stdout==b"before False\nafter True\n" and b"linked property setter requires a previous canonical property in the current class namespace" in native.stderr,(label,"actual raw wrong type refused",native)
            assert native.stdout!=refs[0].stdout,(label,"explicit non-CP guard")
        elif expected=="combo_reflected_guard":
            assert native.returncode==1 and not native.stdout and b"linked diamond requires exact committed classes from current compiled module executions" in native.stderr,(label,native)
        elif expected in ("combo_wrong_raw","canonical_shadow_guard","canonical_mixed_shadow_guard"):
            print("ACTUAL_CACHE_SHADOW_BEHAVIOR",label,eq(native,refs[0]),flush=True)
            assert native.returncode==1 and native.stdout==b"before False\nafter True\n",(label,"mixed candidate cache shadow not refused",native)
            if expected=="combo_wrong_raw":
                assert b"linked method decorator requires a canonical native descriptor in the current class body" in native.stderr,(label,native)
            elif expected=="canonical_mixed_shadow_guard":
                assert b"linked mixed dictionary requires an exact frozen setter and cache layout" in native.stderr,(label,native)
            else:
                assert b"NotImplementedError:" in native.stderr,(label,native)
        if expected not in ("combo_wrong_raw","canonical_shadow_guard","canonical_mixed_shadow_guard","combo_reflected_guard"):
            audit(binary,root,ambient,clean,lambda x:semantic(x)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]

if __name__=="__main__":
    cli,cp39,sha,arm,key=sys.argv[1:]
    check(arm,key,str(Path(cli).resolve()),cp39,sha)
