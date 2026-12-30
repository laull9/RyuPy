"""Exact f7f1fe synchronous nonbinding for-target diagnostic, no product changes."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path.cwd()
WORK = Path(os.environ["WORKROOT"])
OUT = WORK / "receipts"
OUT.mkdir()
H = Path(__file__).resolve().parent
CASES = json.loads((H / "cases.json").read_bytes())
CLI = ROOT / "target/release/ryupy"
BASE = "f7f1fe75d542f0f80acaa8eb35f6a58224070811"
TREE = "2a81b9a2112debd5ec9c6292525aab972e89294c"
PINS = json.loads((H / "pins.json").read_bytes())
assert subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip() == BASE
assert subprocess.check_output(["git","rev-parse","HEAD^{tree}"], text=True).strip() == TREE
assert not subprocess.check_output(["git","status","--porcelain","--untracked-files=no"])
assert set(CASES) == {"leaf_containers","order_custom","empty_control_flow","failure_phases","closure_rebind","range_paths","slice_target","attribute_property","simple_generator_leaf","control_direct","control_flat_unpack","control_nested_unpack","control_nested_protocol"}

def digest(x):
    return hashlib.sha256(x).hexdigest()

def blob(x):
    return hashlib.sha1(b"blob "+str(len(x)).encode()+b"\0"+x).hexdigest()

def source(case):
    if "path" in case:
        data=(ROOT/case["path"]).read_bytes()
        assert blob(data)==PINS[case["path"]]
        return data
    return case["source"].encode("utf-8")

for path, expected in PINS.items():
    assert blob((ROOT/path).read_bytes()) == expected, path
print("PRODUCT", BASE, TREE, "CLI", digest(CLI.read_bytes()), flush=True)
print("SOURCE_EVIDENCE","Actual upstream More-itertools preflight 52810497357 E0100 for prod[i] in it at more.py4810:13; package stopped; no package source rerun",flush=True)
print("SCOPE","synchronous ordinary for leaf target only, original name/unpack and direct assignment controls; no async, ownership/provider, generator lifecycle or descriptor expansion",flush=True)

def run(label,args,cwd,extra=None,timeout=240):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0")
    env.update(extra or {})
    p=subprocess.run(list(map(str,args)),cwd=cwd,env=env,capture_output=True,timeout=timeout)
    (OUT/(label+".stdout.raw")).write_bytes(p.stdout)
    (OUT/(label+".stderr.raw")).write_bytes(p.stderr)
    (OUT/(label+".status.raw")).write_text(str(p.returncode)+"\n")
    print("RAW",label,p.returncode,repr(p.stdout),repr(p.stderr),len(p.stdout),len(p.stderr),digest(p.stdout),digest(p.stderr),flush=True)
    return p.returncode,p.stdout,p.stderr

oracles={}
probe = """import sys,json
print(json.dumps(dict(version=sys.version.split()[0],implementation=sys.implementation.name)))
"""
for arm, version in (("39","3.9.25"),("312","3.12.13")):
    py=WORK/("cp"+arm)/"bin/python"
    rc,out,err=run("cp"+arm+"-identity",[py,"-IBS","-c",probe],WORK)
    assert rc==0 and not err and json.loads(out)=={"version":version,"implementation":"cpython"},(rc,out,err)
    for name,case in CASES.items():
        folder=WORK/("cp"+arm+"-"+name)
        folder.mkdir()
        entry=folder/"entry.py"
        content=source(case)
        entry.write_bytes(content)
        print("SOURCE","cp"+arm,name,blob(content),digest(content),flush=True)
        result=run("cp"+arm+"-"+name,[py,"-IBS",entry],folder)
        assert result[0]==0 and result[1] and not result[2],("CP oracle",arm,name,result)
        oracles[arm,name]=result
        shutil.rmtree(folder)
for name in CASES:
    print("CP_VERSION_EQUAL",name,oracles["39",name]==oracles["312",name],flush=True)

failures=[]
observed={}
def classify(result):
    rc,out,err=result
    if rc!=0 and not out and b"E0100" in err and "不支持该循环目标".encode() in err:
        return "exact-static-leaf-target-wall"
    return "unexpected-result"

def assess(name,arm,result):
    kind=CASES[name]["kind"]
    if kind=="control":
        status="unchanged-control" if result==oracles["312",name] and (oracles["39",name]!=oracles["312",name] or result==oracles["39",name]) else "control-mismatch"
    else:
        status=classify(result)
    print("DIAGNOSTIC",name,arm,kind,status,"cp39_exact",result==oracles["39",name],"cp312_exact",result==oracles["312",name],flush=True)
    observed[name,arm]=status
    if status not in ("unchanged-control","exact-static-leaf-target-wall"):
        failures.append((name,arm,status))

for name,case in CASES.items():
    folder=WORK/("native-"+name)
    folder.mkdir()
    script=folder/"entry.py"
    content=source(case)
    script.write_bytes(content)
    print("SOURCE","native",name,blob(content),digest(content),flush=True)
    for pic in ("0","1"):
        cwd=WORK/("native-"+name+"-jit"+pic)
        cwd.mkdir()
        result=run("native-"+name+"-jit"+pic,[CLI,"--native","run",script,"-I",folder],cwd,{"RYUPY_PIC":pic})
        assess(name,"jit"+pic,result)
    cwd=WORK/("native-"+name+"-buildcwd")
    cwd.mkdir()
    out=WORK/("native-"+name+"-build")
    result=run("native-"+name+"-build",[CLI,"--native",script,"--mode","standalone","-I",folder,"-o",out],cwd,timeout=1200)
    receipts={k:[str(p.relative_to(out)) for p in out.rglob(pattern)] for k,pattern in (
        ("ilc","*.ilc.rsp"),("pe","*.dll"),("host","Host.csproj"),("exe","entry.dist/entry"))}
    print("AOT_PHYSICAL",name,json.dumps(receipts),flush=True)
    if result[0]!=0:
        status=classify(result)
        observe="exact-static-leaf-target-wall" if status=="exact-static-leaf-target-wall" and not any(receipts.values()) else "unexpected-build-failure"
        observed[name,"aot"]=observe
        print("AOT_REJECTED",name,observe,"no_PE_ILC_launcher",not any(receipts.values()),flush=True)
        if observe!="exact-static-leaf-target-wall" or case["kind"]!="new":
            failures.append((name,"aot",observe))
        continue
    if case["kind"]=="new":
        failures.append((name,"aot","new target unexpectedly emitted physical product"))
    dist=out/"entry.dist"
    exe=dist/"entry"
    assert exe.is_file() and exe.read_bytes()[:4]==bytes([127,69,76,70]),name
    assert receipts["ilc"] and receipts["pe"] and receipts["host"],name
    rsp,=list(out.rglob("*.ilc.rsp"))
    text=rsp.read_text(encoding="utf-8-sig")
    assert "RyuPy.Runtime.dll" in text and "entry.dll" in text and "RyuPy.CPython.dll" not in text and "libpython" not in text.lower()
    pe=next(p for p in out.rglob("entry.dll") if p.parent.name.startswith("attempt-"))
    assert pe.read_bytes()[:2]==b"MZ"
    print("PE_ILC_ELF_HASH",name,digest(pe.read_bytes()),digest(rsp.read_bytes()),digest(exe.read_bytes()),flush=True)
    assert not any(p.suffix in (".py",".pyc") or "libpython" in p.name.lower() or p.name in ("cpython-provider.json","ryupy-cpython.json") for p in dist.rglob("*"))
    moved=WORK/("native-"+name+" moved")
    shutil.move(dist,moved)
    shutil.rmtree(folder)
    shutil.rmtree(out)
    assert not folder.exists() and not out.exists()
    cwd=WORK/("native-"+name+"-movedcwd")
    cwd.mkdir()
    loader=WORK/("native-"+name+"-loader")
    result=run("native-"+name+"-moved",[moved/"entry"],cwd,{"PATH":"","PYTHONHOME":"/absent","PYTHONPATH":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(loader)})
    files=list(WORK.glob(loader.name+".*"))
    assert len(files)==1
    raw=files[0].read_bytes()
    assert b"transferring control" in raw and all(x not in raw.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython"))
    (OUT/(name+"-loader.raw")).write_bytes(raw)
    print("MOVED_SOURCE_FREE",name,"loader_sha256",digest(raw),flush=True)
    assess(name,"moved",result)

print("DIAGNOSTIC_SUMMARY",json.dumps({name:{arm:v for (n,arm),v in observed.items() if n==name} for name in CASES},sort_keys=True),flush=True)
(OUT/"summary.json").write_text(json.dumps({"product":BASE,"tree":TREE,"status":"diagnostic-only","observed":{name:{arm:v for (n,arm),v in observed.items() if n==name} for name in CASES},"failures":failures,"compatibility_promoted":False,"performance_claim":False},indent=2)+"\n")
assert not failures,failures
print("FOR_LEAF_TARGET_BASELINE_COMPLETE_NO_PRODUCT_COMPATIBILITY_PROMOTION",flush=True)
