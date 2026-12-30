"""Exact finite imaginary candidate, frozen original/supplemental CP and native old controls."""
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
EXTRA = json.loads((H / "independent-positive-arithmetic.json").read_bytes())
assert set(EXTRA)=={"arithmetic_public"} and not set(EXTRA)&set(CASES)
CASES.update(EXTRA)
CLI = ROOT / "target/release/ryupy"
BASE = "c5f59466b8537f4ba383ea4d06f20719fda8357e"
TREE = "317ad904234b29749501d32a5a5977bafe2dff23"
PINS = json.loads((H / "pins.json").read_bytes())
assert subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip() == BASE
assert subprocess.check_output(["git","rev-parse","HEAD^{tree}"], text=True).strip() == TREE
assert not subprocess.check_output(["git","status","--porcelain","--untracked-files=no"])
assert set(CASES) == {"finite_tokens","basic_arithmetic","shadow_name","functions_defaults","containers_loop","held_nonfinite_literal","held_constant_identity","old_unsupported_construct","control_constructor_numeric","control_constructor_ops","control_constructor_errors","control_float_int","arithmetic_public"}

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
print("SOURCE_EVIDENCE","Actual upstream More-itertools preflight52810497357 E0100 at more.py4959:44 and4979:43 imaginary literals +/-1j; package stopped, no package rerun. Ruff Cargo.lock ba65abf8ba7bfbcc059f7fb9712be5ba9cab6abc ast nodes.rs62d57ffe82adb85bdfbc1e71fa8ed07340ed079c Number::Complex, source evidence only",flush=True)
print("ORIGINAL_RED",52813580132, "CP39 basic_arithmetic exit1, 102B stdout, original stderr raw SHA a632bf0e8190dc0ad084ecf5e0d06038d150d1705e5427fffbd1f9aff08e379a with CI path; held Source unchanged",flush=True)
print("SCOPE","finite imaginary literal diagnostic; constructor numeric/error controls; nonfinite literal and constant identity held; old conversion/overflow/power/format/root reflection controls not promoted; no ownership/provider/ABI/trace authority changes",flush=True)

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
  "39-finite_tokens": [
    0,
    525,
    0,
    "320ced8834fe7b7f85f9309438a613e62cfd5aa8fbbba85bc6085ff998b94ad2",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-basic_arithmetic": [
    1,
    102,
    279,
    "3b6eed015832e322a1e559708c9f43fc8742ba4f636b977ba250151e46d4e5ca",
    "3e29ae5e71b7ad7b8e9f6a6aeeab3b7fe8e64951b14651f2140129fb96a1b0e2"
  ],
  "39-shadow_name": [
    0,
    53,
    0,
    "13a36116c9d0865296e45a051007ba51a538263f2e3a4097f2d61694b5420b5b",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-functions_defaults": [
    0,
    29,
    0,
    "50b563601b5709a8a52b1755e693e72f3911c29fcb1992c57c9069188242a41b",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-containers_loop": [
    0,
    128,
    0,
    "a67929876c3b1bd86a67696b5e70b9da82acb06f79c7f1be50b527ec0c88cbe5",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-held_nonfinite_literal": [
    0,
    49,
    0,
    "8cf55bc566378b0ca550cb6504945a07881b6d56c2df73c583cb77cc7f28415a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-held_constant_identity": [
    0,
    10,
    0,
    "2f2b190ca0cd88a775b9bab75d94ba6ff03509bb6eb19d7000c453c3d46813e1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-old_unsupported_construct": [
    0,
    183,
    0,
    "7d5f05ea925c7eb8a3d2dbc9b5c20079fd5e37d5c6a465d3ca3990ca0780071a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-control_constructor_numeric": [
    1,
    89,
    306,
    "56cc9edec08acd460eb282a6a81b1f182c5d19a2fc23461754c0c918dbb1b0c4",
    "1974933858bb34bead76aaa39f4750bea9b7702606ac8429d5b15d60fa3e9477"
  ],
  "39-control_constructor_ops": [
    0,
    302,
    0,
    "737151637aa604f33336e3d2d2d6ba8c21ceba92a6757d8faa2d0a90ac312617",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-control_constructor_errors": [
    0,
    469,
    0,
    "5ebb601fd9a96dfb8d7d3201309b790a3a7be24297791100a735ee85ed9e58ef",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-control_float_int": [
    0,
    62,
    0,
    "db361c9567564c041c835e38a08eaaba7f52b94271a1cbb4c3d4f9ce69413ee9",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "39-arithmetic_public": [
    0,
    252,
    0,
    "776463793479701908f53b45017ea533c69053087b60a58bb7785e79db3b0747",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-finite_tokens": [
    0,
    525,
    0,
    "320ced8834fe7b7f85f9309438a613e62cfd5aa8fbbba85bc6085ff998b94ad2",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-basic_arithmetic": [
    0,
    243,
    0,
    "6e352d81af1122a5e6ecfd6cca15386e91b4e7cec923523b0dbd1904c4fe179d",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-shadow_name": [
    0,
    53,
    0,
    "13a36116c9d0865296e45a051007ba51a538263f2e3a4097f2d61694b5420b5b",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-functions_defaults": [
    0,
    29,
    0,
    "50b563601b5709a8a52b1755e693e72f3911c29fcb1992c57c9069188242a41b",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-containers_loop": [
    0,
    128,
    0,
    "a67929876c3b1bd86a67696b5e70b9da82acb06f79c7f1be50b527ec0c88cbe5",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-held_nonfinite_literal": [
    0,
    49,
    0,
    "8cf55bc566378b0ca550cb6504945a07881b6d56c2df73c583cb77cc7f28415a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-held_constant_identity": [
    0,
    10,
    0,
    "2f2b190ca0cd88a775b9bab75d94ba6ff03509bb6eb19d7000c453c3d46813e1",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-old_unsupported_construct": [
    0,
    183,
    0,
    "7d5f05ea925c7eb8a3d2dbc9b5c20079fd5e37d5c6a465d3ca3990ca0780071a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-control_constructor_numeric": [
    0,
    232,
    0,
    "59c5f79612e6569f77341eea65ad4d2af4da38ace5f6cff3d3a7e18d8b53d44a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-control_constructor_ops": [
    0,
    302,
    0,
    "737151637aa604f33336e3d2d2d6ba8c21ceba92a6757d8faa2d0a90ac312617",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-control_constructor_errors": [
    0,
    469,
    0,
    "5ebb601fd9a96dfb8d7d3201309b790a3a7be24297791100a735ee85ed9e58ef",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-control_float_int": [
    0,
    62,
    0,
    "db361c9567564c041c835e38a08eaaba7f52b94271a1cbb4c3d4f9ce69413ee9",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "312-arithmetic_public": [
    0,
    252,
    0,
    "776463793479701908f53b45017ea533c69053087b60a58bb7785e79db3b0747",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ]
}
FROZEN_NATIVE_OLD={
  "old_unsupported_construct-jit0": [
    0,
    248,
    0,
    "ebc763b88fb0cbcee922d8eb0863cf375395ec2f49f0e51bdca0651741301000",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "old_unsupported_construct-jit1": [
    0,
    248,
    0,
    "ebc763b88fb0cbcee922d8eb0863cf375395ec2f49f0e51bdca0651741301000",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "old_unsupported_construct-moved": [
    0,
    248,
    0,
    "ebc763b88fb0cbcee922d8eb0863cf375395ec2f49f0e51bdca0651741301000",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_numeric-jit0": [
    0,
    232,
    0,
    "59c5f79612e6569f77341eea65ad4d2af4da38ace5f6cff3d3a7e18d8b53d44a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_numeric-jit1": [
    0,
    232,
    0,
    "59c5f79612e6569f77341eea65ad4d2af4da38ace5f6cff3d3a7e18d8b53d44a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_numeric-moved": [
    0,
    232,
    0,
    "59c5f79612e6569f77341eea65ad4d2af4da38ace5f6cff3d3a7e18d8b53d44a",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_ops-jit0": [
    0,
    302,
    0,
    "737151637aa604f33336e3d2d2d6ba8c21ceba92a6757d8faa2d0a90ac312617",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_ops-jit1": [
    0,
    302,
    0,
    "737151637aa604f33336e3d2d2d6ba8c21ceba92a6757d8faa2d0a90ac312617",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_ops-moved": [
    0,
    302,
    0,
    "737151637aa604f33336e3d2d2d6ba8c21ceba92a6757d8faa2d0a90ac312617",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_errors-jit0": [
    0,
    469,
    0,
    "5ebb601fd9a96dfb8d7d3201309b790a3a7be24297791100a735ee85ed9e58ef",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_errors-jit1": [
    0,
    469,
    0,
    "5ebb601fd9a96dfb8d7d3201309b790a3a7be24297791100a735ee85ed9e58ef",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_constructor_errors-moved": [
    0,
    469,
    0,
    "5ebb601fd9a96dfb8d7d3201309b790a3a7be24297791100a735ee85ed9e58ef",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_float_int-jit0": [
    0,
    62,
    0,
    "db361c9567564c041c835e38a08eaaba7f52b94271a1cbb4c3d4f9ce69413ee9",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_float_int-jit1": [
    0,
    62,
    0,
    "db361c9567564c041c835e38a08eaaba7f52b94271a1cbb4c3d4f9ce69413ee9",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ],
  "control_float_int-moved": [
    0,
    62,
    0,
    "db361c9567564c041c835e38a08eaaba7f52b94271a1cbb4c3d4f9ce69413ee9",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  ]
}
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
        rc,out,err=result
        # Only the two actual original sources containing explicit complex.__complex__ may have
        # this CP-version boundary. Preserve the full raw traceback and verify its exact line.
        if name=="basic_arithmetic" and arm=="39":
            assert rc==1 and len(out)==102 and digest(out)=="3b6eed015832e322a1e559708c9f43fc8742ba4f636b977ba250151e46d4e5ca",result
            assert b'entry.py", line 5, in <module>' in err and b"AttributeError: 'complex' object has no attribute '__complex__'" in err,result
            print("ORIGINAL_CP39_FAILURE_REPRODUCED",name,"same stdout and error line/class/message; actual raw path retained",flush=True)
        elif name in ("basic_arithmetic","control_constructor_numeric") and rc!=0:
            line=b"5" if name=="basic_arithmetic" else b"10"
            assert rc==1 and out and b'entry.py", line '+line+b", in <module>" in err and b"AttributeError: 'complex' object has no attribute '__complex__'" in err,result
            print("CP_VERSION_DESCRIPTOR_BOUNDARY",arm,name,"original source unchanged",flush=True)
        else:
            assert rc==0 and out and not err,("CP oracle",arm,name,result)
        if name=="finite_tokens" and arm=="39":
            assert len(out)==525 and digest(out)=="320ced8834fe7b7f85f9309438a613e62cfd5aa8fbbba85bc6085ff998b94ad2",result
        expected=FROZEN_CP[arm+'-'+name]
        observed_raw=[rc,len(out),len(err),digest(out),digest(err)]
        if rc==0:
            assert observed_raw==expected,(arm,name,observed_raw,expected)
        else:
            # Prior random workspace paths remain raw; compare status, lengths, stdout hash,
            # and exact error source/class/message asserted above, not path-dependent stderr hash.
            assert observed_raw[:4]==expected[:4],(arm,name,observed_raw,expected)
        oracles[arm,name]=result
        shutil.rmtree(folder)
for name in CASES:
    print("CP_VERSION_EQUAL",name,oracles["39",name]==oracles["312",name],flush=True)

failures=[]
observed={}
def classify(result):
    rc,out,err=result
    if rc!=0 and not out and b"E0100" in err and "暂不支持该数值字面量".encode() in err:
        return "exact-static-imaginary-wall"
    return "unexpected-result"

def assess(name,arm,result):
    kind=CASES[name]["kind"]
    rc,out,err=result
    if kind in ("control","old-guard"):
        exact=[rc,len(out),len(err),digest(out),digest(err)]==FROZEN_NATIVE_OLD[name+"-"+arm]
        if kind=="control":
            exact=exact and result==oracles["312",name] and (oracles["39",name]!=oracles["312",name] or result==oracles["39",name])
        status=("unchanged-control" if kind=="control" else "old-held-control") if exact else "old-raw-mismatch"
    elif name=="held_nonfinite_literal":
        status=classify(result)
    elif name=="held_constant_identity":
        # Identity pooling remains held. The actual raw is reported; only the value
        # equality is part of the finite literal contract.
        if result==(0,b"True False\n",b""):
            status="held-identity-observed-difference"
        elif result==(0,b"True True\n",b""):
            status="held-identity-observed-cp-not-admitted"
        else:
            status="unexpected-held-identity-result"
    else:
        exact=result==oracles["312",name] and (oracles["39",name]!=oracles["312",name] or result==oracles["39",name])
        status=("candidate-cp312-explicit-cp39-descriptor-split" if name=="basic_arithmetic" else "candidate-cp-exact") if exact else "raw-mismatch"
    print("DIAGNOSTIC",name,arm,kind,status,"cp39_exact",result==oracles["39",name],"cp312_exact",result==oracles["312",name],flush=True)
    observed[name,arm]=status
    if status not in ("unchanged-control","old-held-control","exact-static-imaginary-wall","candidate-cp-exact","candidate-cp312-explicit-cp39-descriptor-split","held-identity-observed-difference","held-identity-observed-cp-not-admitted"):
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
        observe="exact-static-imaginary-wall" if status=="exact-static-imaginary-wall" and not any(receipts.values()) else "unexpected-build-failure"
        observed[name,"aot"]=observe
        print("AOT_REJECTED",name,observe,"no_PE_ILC_launcher",not any(receipts.values()),flush=True)
        if observe!="exact-static-imaginary-wall" or name!="held_nonfinite_literal":
            failures.append((name,"aot",observe))
        continue
    if name=="held_nonfinite_literal":
        failures.append((name,"aot","nonfinite imaginary literal unexpectedly emitted physical product"))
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
print("IMAGINARY_CANDIDATE_SCOPE_COMPLETE_NO_FORMAL_PROMOTION",flush=True)
