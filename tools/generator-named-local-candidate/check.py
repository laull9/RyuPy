"""同步生成器快槽赋值表达式：候选的独立原生/CPython 物理证据；原诊断断言仅转换四目标。"""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,sys,tempfile

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
cases=json.loads((H/"cases.json").read_bytes())
h=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,audit,provenance,payload=(h[k] for k in ("digest","run","audit","provenance","verify_payload"))
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")
cp={"39":str(Path(CP39).resolve()),"312":str(Path(CP312).resolve())}
named_error="赋值表达式目标并非已验证的模块槽、普通函数快槽或推导外层槽".encode()

def triple(p):
    return p.returncode,p.stdout,p.stderr

def raw(label,p):
    for suffix,value in (("stdout",p.stdout),("stderr",p.stderr),("status",str(p.returncode).encode()+b"\n")):
        (OUT/(label+"."+suffix)).write_bytes(value)
    print("GEN_NAMED_RAW",label,p.returncode,p.stdout,p.stderr,
          "stdout_B",len(p.stdout),"stderr_B",len(p.stderr),
          "stdout_sha256",hashlib.sha256(p.stdout).hexdigest(),
          "stderr_sha256",hashlib.sha256(p.stderr).hexdigest(),flush=True)
    return p

def native_register(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    if q.returncode:
        print("ACTUAL_PE_DECODER_REJECTED",label,q.returncode,q.stderr,flush=True)
        raise AssertionError(("old decoder failed; no physical proof claimed",label))
    d=json.loads(q.stdout)
    assert d["sha256"]==digest(pe)
    regs=[];gen=[]
    for m in d["methods"]:
        for i in (m.get("body") or {}).get("instructions",[]):
            t=i.get("target",{});n=t.get("name","");owner=t.get("owner","")
            if owner=="RyuPy.Runtime.PyModules" and n.startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
            if owner in ("RyuPy.Runtime.PyGenerator","RyuPy.Runtime.PyResume","RyuPy.Runtime.PyGeneratorState"):
                gen.append([m["method"]["name"],i["offset"],t,i["opcode"]])
    assert regs,(label,regs)
    if label!="ordinary_named":
        assert any(x[2]["owner"]=="RyuPy.Runtime.PyGenerator" and x[2]["name"]==".ctor" and x[3]=="0x73" for x in gen),(label,gen)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,generator=gen),indent=2))
    print("ACTUAL_GEN_ENTRY_PE",label,digest(pe),"registered",regs,"generator_sites",gen,flush=True)

provenance.__globals__["verify_register"]=native_register

def artifact_paths(work):
    return sorted(str(p.relative_to(work)) for p in work.rglob("*") if p.is_file() and
                  (p.suffix.lower()==".dll" or p.name.endswith(".ilc.rsp") or p.name=="entry"))

def rejected(label,p,work,target):
    first=re.search(rb"\[E\d+\] Error: [^\n]+",p.stderr)
    artifacts=artifact_paths(work)
    print("GEN_NAMED_STATIC",label,p.returncode,first.group(0) if first else None,artifacts,flush=True)
    assert p.returncode==1 and not p.stdout and first and first.group(0).startswith(b"[E0100]") and not artifacts,(label,first,artifacts)
    if target:
        assert named_error in p.stderr,(label,p.stderr)

def one(label,case):
    source=case["source"].encode()
    with tempfile.TemporaryDirectory(prefix="gen-named-baseline-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp);src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        print("GEN_NAMED_SOURCE",label,digest(entry),len(source),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env,timeout=300)) for t,exe in cp.items()}
        cpref=triple(refs["39"])
        assert cpref==triple(refs["312"]) and cpref[0]==0 and not cpref[2],("unexpected CP baseline split",label)
        mode=case["mode"]
        if mode=="control":
            assert cpref==cp_targets[label.removesuffix("_control")],("independent oracle mismatch",label)
        elif mode=="target":
            cp_targets[label.removesuffix("_target")]=cpref
        jits=[raw("jit-"+label+"-pic"+pic,run([CLI,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=300)) for pic in ("0","1")]
        if mode=="guard":
            for k,jit in enumerate(jits):
                rejected("jit-"+label+"-pic"+str(k),jit,work,mode=="target")
        else:
            assert all(triple(p)==cpref for p in jits),("old control JIT changed",label)
        build=raw("build-"+label,run([CLI,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=1000))
        assert entry.read_bytes()==source
        if mode=="guard":
            rejected("build-"+label,build,work,mode=="target")
            print("GEN_NAMED_DIAGNOSTIC_CLASS",label,"old-static-E0100",flush=True)
            return
        assert build.returncode==0,("old physical control not reached",label)
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        proof=provenance(dest,dist/"entry",RUNTIME_SHA,label,None)
        assert list(bundle.iterdir())==[bundle/"entry"]
        proof.update(payload(dist,bundle/"entry",src/"replay",env))
        print("ACTUAL_GEN_ILC_ONEFILE",label,json.dumps(proof,sort_keys=True),flush=True)
        moved=work/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src);assert not src.exists() and list(moved.iterdir())==[binary]
        assert binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==proof["launcher_sha256"]
        scratch=work/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=raw("moved-"+label,run([binary],ambient,clean,timeout=300))
        assert triple(native)==cpref,("old physical control differs from dual CP",label)
        audit(binary,work,ambient,clean,lambda p:triple(p)==cpref,label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        print("GEN_NAMED_DIAGNOSTIC_CLASS",label,"target-physical-dual-CP-exact" if mode=="target" else "old-physical-dual-CP-exact",flush=True)

cp_targets={}
for label,case in cases.items():
    if case["group"]==GROUP:
        one(label,case)
print("GEN_NAMED_CANDIDATE_COMPLETE",GROUP,flush=True)
