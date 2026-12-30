"""Replay all original compress fixtures on exact native candidate, compare frozen CP receipts."""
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
BASE = "a44967ea89d992db4a2a5cce67a527f64116140c"
TREE = "e1bce12c2533477ba575420d869d0107b07f150c"
PINS = json.loads((H / "pins.json").read_bytes())
assert subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip() == BASE
assert subprocess.check_output(["git","rev-parse","HEAD^{tree}"], text=True).strip() == TREE
assert not subprocess.check_output(["git","status","--porcelain","--untracked-files=no"])
assert set(CASES) == {"import_probe","identity_values","binding","exhaustion","errors_truth","reentry","nested","held_descriptor_pickle","held_subclass","old_indexed_fallback","control_mix","control_starmap","control_filter","control_count"}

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
print("CP_SOURCE_EVIDENCE",
      "CPython v3.9.25 Modules/itertoolsmodule.c fae5560ab714585b19afdeae406e2118ddee8829 Lib/test/test_itertools.py 802f7b8f851dce87704c9ee8f75997dafbe2cd4a",
      "CPython v3.12.13 Modules/itertoolsmodule.c 12708f49bdea10466dd3261feb166b02f34ce8f9 Lib/test/test_itertools.py 7378c5faf51bc56b0ffa13e5c0371f635dddea40",
      "source pin evidence, NOT proof of loaded CP C blob",
      flush=True)
print("SCOPE", "local bounded candidate only; no more-itertools/giant/provider/foreign/subclass/pickle/class-descriptor/lifecycle admission", flush=True)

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

FROZEN_CP={
  "39-import_probe": [
    0,
    47,
    0,
    "9fca58cc0ae281cf03c00d5ca7a712f399d74aefc96a4e5b8fcc8058744722b3",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-identity_values": [
    0,
    273,
    0,
    "016dfe0f5833ba9d3b032475f56cf977545c7fa339ad8c82159b21e773ff29be",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-binding": [
    0,
    960,
    0,
    "0459c41ae15bfeef11faca5895dd32bfb86c85a31d9fe0ea11f014912a71e35b",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-exhaustion": [
    0,
    390,
    0,
    "ebc260937bf7393ec9dd07bf1660ae17b2693ed3f685a4843bccd1199a34789a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-errors_truth": [
    0,
    553,
    0,
    "0ebf5350971128b1b941b2969fed1fa21d1cbde0d982a7f81ce96a46fb21d912",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-reentry": [
    0,
    198,
    0,
    "27807ea5064124185ea60ebbe1b03e49addf4b4f543aa20168fe1ae73af1c23a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-nested": [
    0,
    156,
    0,
    "d9a421ff0990cfcf0f3adb9cf20cabd86bcfaf242ae26c99b0b1404d37c6e3cb",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-held_descriptor_pickle": [
    0,
    69,
    0,
    "7e936d12609693dfbd8cb25e295fe5fd99dfd4c973c435b30c332502c5ab2283",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-held_subclass": [
    0,
    23,
    0,
    "5b07dd05a532eb4ad99d70d1ad53fb61e4f66c24432023e9dd355a8a081b6537",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-old_indexed_fallback": [
    0,
    19,
    0,
    "bf55980f0f8dca44f31c1a881972d0c94bb27a25c8a5f8c5b996e70e09624c8d",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-control_mix": [
    0,
    112,
    0,
    "6282d2f2a805e8958e0ad3d6d7c3efda8087c401b106eeed606315925a9b4ffb",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-control_starmap": [
    0,
    131,
    0,
    "b2d6fa6aa1cc6658120eca11b170510df5cc8a0ae476bbc3c15e2ff780bd4fd7",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-control_filter": [
    0,
    256,
    0,
    "ff94342c1f05a88192d3a47610e3015271d87224da2a96d7e30477a679141ecd",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-control_count": [
    0,
    60,
    0,
    "c8be6efe0aa8a29ade69b4cc76e588294194ba2baac6114eefa6e6d5f3172c1f",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-import_probe": [
    0,
    47,
    0,
    "9fca58cc0ae281cf03c00d5ca7a712f399d74aefc96a4e5b8fcc8058744722b3",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-identity_values": [
    0,
    273,
    0,
    "016dfe0f5833ba9d3b032475f56cf977545c7fa339ad8c82159b21e773ff29be",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-binding": [
    0,
    960,
    0,
    "0459c41ae15bfeef11faca5895dd32bfb86c85a31d9fe0ea11f014912a71e35b",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-exhaustion": [
    0,
    390,
    0,
    "ebc260937bf7393ec9dd07bf1660ae17b2693ed3f685a4843bccd1199a34789a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-errors_truth": [
    0,
    553,
    0,
    "0ebf5350971128b1b941b2969fed1fa21d1cbde0d982a7f81ce96a46fb21d912",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-reentry": [
    0,
    198,
    0,
    "27807ea5064124185ea60ebbe1b03e49addf4b4f543aa20168fe1ae73af1c23a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-nested": [
    0,
    156,
    0,
    "d9a421ff0990cfcf0f3adb9cf20cabd86bcfaf242ae26c99b0b1404d37c6e3cb",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-held_descriptor_pickle": [
    0,
    133,
    0,
    "b44bffab0b98080f9d53f13a34476b546803b7fe4ab846e6a15661e8449e4b0b",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-held_subclass": [
    0,
    23,
    0,
    "5b07dd05a532eb4ad99d70d1ad53fb61e4f66c24432023e9dd355a8a081b6537",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-old_indexed_fallback": [
    0,
    19,
    0,
    "bf55980f0f8dca44f31c1a881972d0c94bb27a25c8a5f8c5b996e70e09624c8d",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-control_mix": [
    0,
    112,
    0,
    "6282d2f2a805e8958e0ad3d6d7c3efda8087c401b106eeed606315925a9b4ffb",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-control_starmap": [
    0,
    131,
    0,
    "b2d6fa6aa1cc6658120eca11b170510df5cc8a0ae476bbc3c15e2ff780bd4fd7",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-control_filter": [
    0,
    256,
    0,
    "ff94342c1f05a88192d3a47610e3015271d87224da2a96d7e30477a679141ecd",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-control_count": [
    0,
    60,
    0,
    "c8be6efe0aa8a29ade69b4cc76e588294194ba2baac6114eefa6e6d5f3172c1f",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ]
}
oracles={}
probe = """import sys,itertools,json
from itertools import compress
print(json.dumps(dict(version=sys.version.split()[0],implementation=sys.implementation.name,origin=itertools.__spec__.origin,canonical=compress is itertools.compress and type(compress) is type and compress.__module__=="itertools" and compress.__name__=="compress")))
"""
for arm, version in (("39","3.9.25"),("312","3.12.13")):
    py=WORK/("cp"+arm)/"bin/python"
    rc,out,err=run("cp"+arm+"-identity",[py,"-IBS","-c",probe],WORK)
    assert rc==0 and not err and json.loads(out)=={"version":version,"implementation":"cpython","origin":"built-in","canonical":True},(rc,out,err)
    for name,case in CASES.items():
        folder=WORK/("cp"+arm+"-"+name)
        folder.mkdir()
        entry=folder/"entry.py"
        content=source(case)
        entry.write_bytes(content)
        print("SOURCE","cp"+arm,name,blob(content),digest(content),flush=True)
        result=run("cp"+arm+"-"+name,[py,"-IBS",entry],folder)
        assert result[0]==0 and result[1] and not result[2],("CP oracle",arm,name,result)
        assert [result[0],len(result[1]),len(result[2]),digest(result[1]),digest(result[2])]==FROZEN_CP[arm+"-"+name],("frozen original CP raw",arm,name,result)
        oracles[arm,name]=result
        shutil.rmtree(folder)
for name in CASES:
    print("CP_VERSION_EQUAL",name,oracles["39",name]==oracles["312",name],flush=True)
    assert oracles["39","old_indexed_fallback"]==(0,b"old-indexed [8, 9]\n",b"")
    assert oracles["312","old_indexed_fallback"]==(0,b"old-indexed [8, 9]\n",b"")

failures=[]
observed={}
def classify(result):
    rc,out,err=result
    if rc==0:
        return "unexpected-success"
    if not out and b"ImportError" in err and b"cannot import name 'compress' from 'itertools'" in err:
        return "missing-native-api"
    if not out and re.search(rb"\bE(?:0002|0100)\b",err):
        return "static-first-wall"
    return "unexpected-failure"

def assess(name,arm,result):
    kind=CASES[name]["kind"]
    if kind in ("control","missing"):
        status=("unchanged-control" if kind=="control" else "candidate-cp-exact") if result==oracles["312",name] and result==oracles["39",name] else "raw-mismatch"
    elif kind=="old-held":
        status="old-indexed-boundary" if result==(0,b"old-indexed TypeError\n",b"") else "old-boundary-mismatch"
    elif kind=="held-static":
        rc,out,err=result
        if classify(result)=="static-first-wall":
            status="held-static"
        elif rc!=0 and not out and b"ImportError" not in err and re.search(rb"(?:TypeError|NotImplementedError)",err) and re.search(rb"(?:base|native|compress|subclass)",err,re.I):
            status="held-runtime-base"
        else:
            status="unexpected-held-result"
    else:
        raise AssertionError(kind)
    print("DIAGNOSTIC",name,arm,kind,status,"cp39_exact",result==oracles["39",name],"cp312_exact",result==oracles["312",name],flush=True)
    observed[name,arm]=status
    if status not in ("unchanged-control","candidate-cp-exact","old-indexed-boundary","held-static","held-runtime-base"):
        failures.append((name,arm,status))

for name,case in CASES.items():
    if case["kind"]=="cp-held":
        print("HELD_CP_ONLY",name,"not executed native; pickle/reflection remain outside design",flush=True)
        continue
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
        observe="static-first-wall" if status=="static-first-wall" and not any(receipts.values()) else "unexpected-build-failure"
        observed[name,"aot"]=observe
        print("AOT_REJECTED",name,observe,"no_PE_ILC_launcher",not any(receipts.values()),flush=True)
        if observe!="static-first-wall" or case["kind"]!="held-static":
            failures.append((name,"aot",observe))
        continue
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
(OUT/"summary.json").write_text(json.dumps({"product":BASE,"tree":TREE,"status":"candidate-scoped-validation","observed":{name:{arm:v for (n,arm),v in observed.items() if n==name} for name in CASES},"failures":failures,"compatibility_promoted":False,"performance_claim":False},indent=2)+"\n")
assert not failures,failures
print("COMPRESS_CANDIDATE_SCOPE_COMPLETE_NO_FORMAL_PROMOTION",flush=True)
