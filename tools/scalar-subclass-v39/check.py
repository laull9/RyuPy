"""Read-only exact-product diagnostic: real scalar subclasses, independent CP oracles."""
import ast,hashlib,json,os,runpy,shutil,subprocess,sys,tempfile,types
from pathlib import Path

root=Path.cwd()
H=Path(__file__).parent
sys.path.insert(0,str(root/"tests/aot/int_layout"))
import gate as old
h=runpy.run_path(str(root/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,audit,provenance,verify_payload=(h[k] for k in ("digest","run","audit","provenance","verify_payload"))
cases=json.loads((H/"cases.json").read_text())
original=set(cases)
cases.update(json.loads((H/"new_cases.json").read_text()))
old_raw=json.loads((H/"baseline_actual.json").read_text())

def expected_result(arm,key,refs):
    if arm=="default" or key not in original or key=="priority":
        # Error text uses the existing CP3.12 contract; other data positives are dual-oracle exact.
        if key!="data_error_types": assert result(refs[0])==result(refs[1])
        return result(refs[1])
    old=old_raw[key]
    raw=ast.literal_eval(old["stdout"])
    cp=refs[1].stdout
    old_lines=raw.splitlines(keepends=True)
    cp_by_key={line.split(b" ",1)[0]:line for line in cp.splitlines(keepends=True)}
    if key=="members": changed={b"real",b"imag",b"numerator",b"denominator"}
    elif key=="descriptor": changed={b"class-real",b"root-get"}
    else: changed=set()
    if key=="version":
        assert b"real-get" not in cp_by_key
        old_lines=[line for line in old_lines if not line.startswith(b"real-get ")]
    stdout=b"".join(cp_by_key[line.split(b" ",1)[0]] if line.split(b" ",1)[0] in changed else line for line in old_lines)
    return old["exit"],stdout,ast.literal_eval(old["stderr"])

def result(p): return p.returncode,p.stdout,p.stderr
def semantic(p): return p.returncode,p.stdout,p.stderr if p.returncode==0 else p.stderr.splitlines()[-1:]
def show(label,p):
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return p

def actual_register(pe,manifest,label,names):
    decoder=root/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],root,os.environ,timeout=180)
    assert q.returncode==0,q.stderr
    d=json.loads(q.stdout)
    assert d["sha256"]==digest(pe)
    rows={m["name"]:m for m in json.loads(manifest.read_bytes())["modules"]}
    assert set(rows)==names
    plans=[];calls=[];register=[]
    for m in d["methods"]:
        name=m["method"]["name"]
        for i in (m.get("body") or {}).get("instructions",[]):
            t=i.get("target",{}); n=t.get("name")
            if n=="PrepareIntSubclass":
                assert t["owner"]=="RyuPy.Runtime.PyOps" and t["signature_hex"],t
                plans.append((name,i["offset"],t))
            if n in {"MakeClass","FinalizeOrdinaryClass","PublishOrdinaryClass","GetAttr","PrepareMethod","CallValue","SetAttr","DelAttr"}:
                calls.append((name,i["offset"],t))
            if n=="RegisterSourceLocated" and t.get("owner")=="RyuPy.Runtime.PyModules": register.append((name,i["offset"],t))
    assert len(register)==len(names)
    arm,key=label.split("/",1)
    expected=2 if key in ("non_data","data_shadow","data_cross") else (0 if key in ("primitive","false_name") else 1)
    assert len(plans)==expected and (arm=="explicit" or expected==0),(label,plans)
    print("ACTUAL_INT_PE",label,digest(pe),plans,register,calls,flush=True)

def runtime_abi(pe,label):
    from contextlib import redirect_stdout
    import io
    reader=root/"tests/validation/source_provenance/ci/pe_metadata.py"
    assert digest(reader)=="a43bf4bb9e89ceb169b89a67c8817e8cf2312429cb251a0f36f1b9da8f469bc3"
    original=sys.argv[:];sys.argv=[str(reader),str(pe)]
    try:
        with redirect_stdout(io.StringIO()): m=runpy.run_path(str(reader))
    finally: sys.argv=original
    t,sig,string=m["tables"],m["signature"],m["string"]
    defs=[]
    for i,row in enumerate(t[2]):
        if (string(row[1]),string(row[2]))!=("PyOps","RyuPy.Runtime"): continue
        end=t[2][i+1][5] if i+1<len(t[2]) else len(t[6])+1
        for meth in t[6][row[5]-1:end-1]:
            if string(meth[3])=="PrepareIntSubclass":
                assert meth[2]&0x10
                defs.append(sig(meth[4]))
    assert defs==(["00021c0e1d1c"] if label.startswith("explicit/") else []),(label,defs)
    print("ACTUAL_INT_RUNTIME_ABI",label,digest(pe),defs,flush=True)
provenance.__globals__["verify_register"]=actual_register
provenance.__globals__["verify_runtime_abi"]=runtime_abi

def trial(arm,key,cli,cp39,runtime_sha,env):
    label=arm+"/"+key
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        work=Path(tmp);src=work/"source";src.mkdir();entry=src/"entry.py";dest=src/"out"
        files={"entry.py":cases[key]} if isinstance(cases[key],str) else cases[key]
        names={"__main__" if path=="entry.py" else path[:-3].replace("/",".") for path in files}
        for path,source in files.items():
            (src/path).write_text(source,encoding="utf-8",newline="\n")
            print("SCALAR_INPUT",label,path,digest(src/path),flush=True)
        ambient=work/"ambient";ambient.mkdir()
        refs=[show("CP-"+v+" "+label,run([cp,"-IBS",entry],ambient,env)) for v,cp in (("39",cp39),("312",sys.executable))]
        assert all(p.returncode==0 and p.stdout and not p.stderr for p in refs),(label,refs)
        jit=[show("JIT-"+pic+" "+label,run([cli,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=180)) for pic in ("0","1")]
        print("SCALAR_JIT_RESULT",label,"CP_same",result(refs[0])==result(refs[1]),"PIC_same_semantic",semantic(jit[0])==semantic(jit[1]),"matches",[[result(p)==result(cp) for cp in refs] for p in jit],flush=True)
        build=show("BUILD "+label,run([cli,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=900))
        assert all((src/path).read_bytes()==source.encode() for path,source in files.items())
        must_static=arm=="default" and key=="members"
        if build.returncode:
            assert build.returncode==1 and b"E0100" in build.stderr and not list(dest.rglob("entry.dll")) and not list(dest.rglob("*.ilc.rsp")) and not list(dest.rglob("entry.onefile/entry")),(label,build)
            if must_static:
                assert old.UNKNOWN.encode() in build.stderr and all(z.returncode==1 and old.UNKNOWN.encode() in z.stderr for z in jit)
            print("SCALAR_STATIC_NO_PE_ILC_LAUNCHER",label,flush=True)
            assert must_static,(label,"previously executable or new data control unexpectedly rejected")
            return
        assert not must_static,(label,"default granted int subclass")
        receipt=provenance(dest,dest/"entry.dist"/"entry",runtime_sha,label,names)
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        assert list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print("SCALAR_ILC_ONEFILE",label,json.dumps(receipt,sort_keys=True),flush=True)
        moved=work/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry");shutil.rmtree(src)
        assert not src.exists() and list(moved.iterdir())==[binary] and binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==receipt["launcher_sha256"]
        scratch=work/"scratch";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=show("MOVED "+label,run([binary],ambient,clean,timeout=180))
        matches=[result(native)==result(p) for p in refs]
        print("SCALAR_MOVED_RESULT",label,"matches",matches,"same_jit_semantic",[semantic(native)==semantic(j) for j in jit],flush=True)
        audit(binary,work,ambient,clean,lambda p:semantic(p)==semantic(native),label.replace("/","-"))
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        expected=expected_result(arm,key,refs)
        assert result(native)==expected and all(result(j)==expected for j in jit),(label,"expected exact data-only delta and old method boundary",expected,result(native),[result(j) for j in jit])
        print("SCALAR_EXACT_SCOPED_RESULT",label,flush=True)

if __name__=="__main__":
    arm,cli,cp39,runtime_sha,out=sys.argv[1:]
    cli=str(Path(cli).resolve())
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")
    evidence=Path(out);evidence.mkdir()
    legacy=types.SimpleNamespace(baseline=arm=="default",onefile=True,cp39=Path(cp39),cli=Path(cli),evidence=evidence,env=env,runtime_sha=runtime_sha)
    failed=False
    for key in ("entry","allocation"):
        try:
            old.check(legacy,old.HERE/(key+".py"))
            if arm=="explicit":
                assert old.gate.streams(evidence/key/"onefile","native")==(old.oracle(old.HERE/(key+".py"),sys.executable),b"")
            print("ORIGINAL_INT_GATE_UNCHANGED",arm,key,flush=True)
        except Exception as e:
            print("ORIGINAL_INT_GATE_FAILURE",arm,key,repr(e),flush=True)
            failed=True
    for key in (("members","primitive","false_name") if arm=="default" else cases):
        try: trial(arm,key,cli,cp39,runtime_sha,env)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print("SCALAR_DIAG_FAILURE",arm,key,repr(e),flush=True)
            failed=True
    assert not failed, "one or more diagnostic checks failed"
