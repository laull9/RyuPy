"""Exact-product binder baseline. All comparisons are descriptive, not improvement or speed claims."""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,subprocess,sys,tempfile
from contextlib import redirect_stdout
import io

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
cases=json.loads((H/"cases.json").read_bytes())
# Immutable original live receipts: 52695478977 jobs 163082119075 and 163082119320.
frozen={
  "cp39-fast_defaults": [
    0,
    115,
    0,
    "a4c534931a08f2ba82fb202f1c9225b81411c47694d668fd921539b05fbe15c0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-fast_defaults": [
    0,
    115,
    0,
    "a4c534931a08f2ba82fb202f1c9225b81411c47694d668fd921539b05fbe15c0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-fast_defaults-pic0": [
    0,
    115,
    0,
    "a4c534931a08f2ba82fb202f1c9225b81411c47694d668fd921539b05fbe15c0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-fast_defaults-pic1": [
    0,
    115,
    0,
    "a4c534931a08f2ba82fb202f1c9225b81411c47694d668fd921539b05fbe15c0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-fast_defaults": [
    0,
    115,
    0,
    "a4c534931a08f2ba82fb202f1c9225b81411c47694d668fd921539b05fbe15c0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-variadics": [
    0,
    151,
    0,
    "e93c1ab4b777824b262bf5ce2e3d4c094775867c868e1488cf5181619b8c41d6",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-variadics": [
    0,
    151,
    0,
    "e93c1ab4b777824b262bf5ce2e3d4c094775867c868e1488cf5181619b8c41d6",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-variadics-pic0": [
    0,
    152,
    0,
    "b2368d65a424a2059cb49441353c7f30521192427e0cb015599494f2c1a601d2",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-variadics-pic1": [
    0,
    152,
    0,
    "b2368d65a424a2059cb49441353c7f30521192427e0cb015599494f2c1a601d2",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-variadics": [
    0,
    152,
    0,
    "b2368d65a424a2059cb49441353c7f30521192427e0cb015599494f2c1a601d2",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-errors": [
    0,
    1186,
    0,
    "22d21b2a9c4f9f2f2b3f910c5d6794fc7ab2ce1b30b23bc62e07e72c65fa7547",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-errors": [
    0,
    1186,
    0,
    "22d21b2a9c4f9f2f2b3f910c5d6794fc7ab2ce1b30b23bc62e07e72c65fa7547",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-errors-pic0": [
    0,
    1108,
    0,
    "970cbb6a975bfbe8617a3ef370b4a66ae18257395e7c41af05dfc30c840b8785",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-errors-pic1": [
    0,
    1108,
    0,
    "970cbb6a975bfbe8617a3ef370b4a66ae18257395e7c41af05dfc30c840b8785",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-errors": [
    0,
    1108,
    0,
    "970cbb6a975bfbe8617a3ef370b4a66ae18257395e7c41af05dfc30c840b8785",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-reentry": [
    0,
    130,
    0,
    "7c5ea15b9ca9a5c22f07edde599c7833295bbde86bd204edfe617deb0da99436",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-reentry": [
    0,
    130,
    0,
    "7c5ea15b9ca9a5c22f07edde599c7833295bbde86bd204edfe617deb0da99436",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-reentry-pic0": [
    0,
    130,
    0,
    "7c5ea15b9ca9a5c22f07edde599c7833295bbde86bd204edfe617deb0da99436",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-reentry-pic1": [
    0,
    130,
    0,
    "7c5ea15b9ca9a5c22f07edde599c7833295bbde86bd204edfe617deb0da99436",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-reentry": [
    0,
    130,
    0,
    "7c5ea15b9ca9a5c22f07edde599c7833295bbde86bd204edfe617deb0da99436",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-logging_original": [
    0,
    160,
    0,
    "0508efd5bcda57853b073095c23a1e2ec1d973569da365b3e5afdbf123f2f771",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-logging_original": [
    0,
    160,
    0,
    "0508efd5bcda57853b073095c23a1e2ec1d973569da365b3e5afdbf123f2f771",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-logging_original-pic0": [
    0,
    160,
    0,
    "0508efd5bcda57853b073095c23a1e2ec1d973569da365b3e5afdbf123f2f771",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-logging_original-pic1": [
    0,
    160,
    0,
    "0508efd5bcda57853b073095c23a1e2ec1d973569da365b3e5afdbf123f2f771",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-logging_original": [
    0,
    160,
    0,
    "0508efd5bcda57853b073095c23a1e2ec1d973569da365b3e5afdbf123f2f771",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-cli_logging_original": [
    0,
    19,
    0,
    "4fe4f5a1c27fd1948a301b30847cd9fc09a892ae2c222ac10c6c0f6614d5d976",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-cli_logging_original": [
    0,
    19,
    0,
    "4fe4f5a1c27fd1948a301b30847cd9fc09a892ae2c222ac10c6c0f6614d5d976",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-cli_logging_original-pic0": [
    0,
    19,
    0,
    "4fe4f5a1c27fd1948a301b30847cd9fc09a892ae2c222ac10c6c0f6614d5d976",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-cli_logging_original-pic1": [
    0,
    19,
    0,
    "4fe4f5a1c27fd1948a301b30847cd9fc09a892ae2c222ac10c6c0f6614d5d976",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-cli_logging_original": [
    0,
    19,
    0,
    "4fe4f5a1c27fd1948a301b30847cd9fc09a892ae2c222ac10c6c0f6614d5d976",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp39-textwrapper_original": [
    0,
    2340,
    0,
    "71e7fea52b94fa89428fa81c3daa8305eda6acb9c2251e57bca482d4a9d95fb0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "cp312-textwrapper_original": [
    0,
    2340,
    0,
    "71e7fea52b94fa89428fa81c3daa8305eda6acb9c2251e57bca482d4a9d95fb0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-textwrapper_original-pic0": [
    0,
    2340,
    0,
    "71e7fea52b94fa89428fa81c3daa8305eda6acb9c2251e57bca482d4a9d95fb0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "jit-textwrapper_original-pic1": [
    0,
    2340,
    0,
    "71e7fea52b94fa89428fa81c3daa8305eda6acb9c2251e57bca482d4a9d95fb0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "moved-textwrapper_original": [
    0,
    2340,
    0,
    "71e7fea52b94fa89428fa81c3daa8305eda6acb9c2251e57bca482d4a9d95fb0",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ]
}
frozen_source={
  "fast_defaults": "469a00b70f181ad226753975d93f7660ab480b104b6c737e68f7e09ab8a0164c",
  "variadics": "37784a8e3ffa3235dcec8f4057d0f10d5b750fcc0bb5915c833b243f214ccc0b",
  "errors": "de793722e26539de1009595848fb3e8011a93e1336f13dc9ddd1da031af8ed37",
  "reentry": "2f8dc44fd3914511ad0cad4901b19dc4e867b48e8539c17b763669de5213cfc6",
  "logging_original": "00c714295d80987ce568ab368d880097efc4de51579cf2b23cf8f008d55d5c41",
  "cli_logging_original": "784d85011f2980d9f6281ea7e4f925fa1dc74855144a95b0e68e91c1e0562b14",
  "textwrapper_original": "576bae67c6289c53db5f34f5d0284dfaa03fc3c5c71af2ad2a45fc2a77c59dc8"
}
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
    if label.startswith(("cp39-","cp312-","jit-","moved-")):
        actual=[p.returncode,len(p.stdout),len(p.stderr),hashlib.sha256(p.stdout).hexdigest(),hashlib.sha256(p.stderr).hexdigest()]
        assert actual==frozen[label],(label,actual,frozen[label])
        print("UNCHANGED_ORIGINAL_RAW",label,flush=True)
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
    actual=[]
    for i,row in enumerate(tables[2]):
        if (string(row[1]),string(row[2]))!=("PyBinder","RyuPy.Runtime"):continue
        end=tables[2][i+1][5] if i+1<len(tables[2]) else len(tables[6])+1
        for method in tables[6][row[5]-1:end-1]:
            if string(method[3])=="Bind":
                assert method[2]&0x10
                actual.append(sig(method[4]))
    assert actual==["00051d1c1280b41d1c1d0e1d1c1d1c"],actual
    print("ACTUAL_RUNTIME_BINDER_METHODDEF",label,digest(pe),actual,flush=True)

def native_register(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    assert q.returncode==0,q.stderr
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[];routes=[]
    for m in d["methods"]:
        for i in (m.get("body") or {}).get("instructions",[]):
            t=i.get("target",{}); n=t.get("name",""); owner=t.get("owner","")
            item=[m["method"]["name"],i["offset"],t]
            if owner=="RyuPy.Runtime.PyModules" and n.startswith("Register"):regs.append(item)
            if owner=="RyuPy.Runtime.PyBinder" and n=="Bind" or owner.startswith("RyuPy.Runtime.") and (
               n.startswith("CallValue") or n.startswith("CallMethod") or n in {"InvokePrepared","InvokeBound","BindArgs"}):
                routes.append(item)
    assert regs
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(routes,indent=2))
    print("ACTUAL_ENTRY_PE",label,digest(pe),"registered",regs,"binder_memberrefs",
          [r for r in routes if r[2].get("owner")=="RyuPy.Runtime.PyBinder"],"route_count",len(routes),flush=True)
    # Presence alone does not prove invocation count or hot path frequency.

provenance.__globals__["verify_register"]=native_register
provenance.__globals__["verify_runtime_abi"]=runtime_abi

def original_source(case):
    if "path" not in case:return case["source"].encode()
    p=ROOT/case["path"]
    blob=subprocess.check_output(["git","hash-object",p],cwd=ROOT,text=True).strip()
    assert blob==case["blob"],(p,blob)
    return p.read_bytes()

def one(label,case):
    source=original_source(case)
    with tempfile.TemporaryDirectory(prefix="binder-baseline-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp);src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        assert digest(entry)==frozen_source[label]
        print("SOURCE_SHA",label,digest(entry),len(source),"original",case.get("path"),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env,timeout=180)) for t,exe in cp.items()}
        assert all(p.returncode==0 for p in refs.values()),("CP input did not complete",label)
        print("CP_VERSION_EQUAL",label,triple(refs["39"])==triple(refs["312"]),flush=True)
        jits=[raw("jit-"+label+"-pic"+pic,run([CLI,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=180)) for pic in ("0","1")]
        print("JIT_EXACT",label,[[triple(p)==triple(refs[t]) for t in cp] for p in jits],flush=True)
        build=raw("build-"+label,run([CLI,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=1000))
        assert entry.read_bytes()==source and original_source(case)==source
        if build.returncode:
            artifacts=list(dest.rglob("entry.dll"))+list(dest.rglob("*.ilc.rsp"))+list(dest.rglob("entry.onefile/entry"))
            first=re.search(rb"\[E\d+\] Error: [^\n]+",build.stderr)
            print("STATIC_FAILURE_STAGE",label,build.returncode,first.group(0) if first else None,[str(x) for x in artifacts],flush=True)
            if build.returncode==1 and first and not artifacts:
                raise AssertionError(("original built and moved; new static refusal",label))
            raise AssertionError(("unclassified build failure",label,artifacts))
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
        native=raw("moved-"+label,run([binary],ambient,clean,timeout=180))
        audit(binary,work,ambient,clean,lambda p:semantic(p)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        print("NATIVE_MOVED_DIFF",label,{"cp39":triple(native)==triple(refs["39"]),"cp312":triple(native)==triple(refs["312"]),"jit_exact":[triple(native)==triple(p) for p in jits],"jit_semantic":[semantic(native)==semantic(p) for p in jits]},flush=True)

failed=False
for key,case in cases.items():
    if case["group"]!=GROUP:continue
    try:one(key,case)
    except Exception as exc:
        import traceback
        traceback.print_exc();print("DIAGNOSTIC_INCOMPLETE",key,repr(exc),flush=True);failed=True
assert not failed,"diagnostic incomplete"
print("DIAGNOSTIC_COMPLETE_NOT_A_COMPATIBILITY_OR_SPEED_CLAIM",GROUP,flush=True)
