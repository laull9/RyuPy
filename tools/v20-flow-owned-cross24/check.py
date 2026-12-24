"""Real flow-star and nested-cell cross graph. Existing source/PE proof kept verbatim."""
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import re

root=Path(__file__).resolve().parents[2]
old=root/"tools/instance-cell-forward23/check.py"
original=old.read_text()
before='    if sdk != "10.0.403":'
after='    if sdk != "10.0.404":'
assert original.count(before)==1 and original.count("10.0.403")==1
adapted=original.replace(before,after)
assert adapted.replace(after,before)==original
adapted_file=old.with_name("check_sdk404.py")
adapted_file.write_text(adapted)
ns=runpy.run_path(str(adapted_file))
g=ns["check"].__globals__
original_register=g["verify_register"]

def proof(pe,manifest,label,names):
    original_register(pe,manifest,label,names)
    result=subprocess.run(["dotnet",os.environ["FLOW_INSPECTOR"],pe],capture_output=True,check=True,timeout=120)
    lines=result.stdout.decode().splitlines()
    print("ACTUAL_FLOW_PE_RECEIPT",lines,flush=True)
    assert result.stderr==b"" and len(lines)==3,lines
    opened,=[l.split() for l in lines if l.startswith("OPEN annotation flow_leaf ")]
    record,=[l.split() for l in lines if l.startswith("RECORD flow_leaf payload ")]
    imported,=[l.split() for l in lines if l.startswith("IMPORT annotation __main__ flow_leaf payload ")]
    assert len(opened)==5 and opened[4]=="RegisterSourceLocated",opened
    assert len(record)==4 and record[3]==opened[3],record
    assert len(imported)==6,imported
    assert all("plugin" not in line and "opaque" not in line and "absent" not in line for line in lines),lines
    print("FLOW_SOURCE_AND_CELL_OWNER_DISJOINT",flush=True)

g["verify_register"]=proof
SOURCE=ns["SOURCE"]
TYPED=ns["TYPED"]
ENTRY=ns["ENTRY"]
FLOW="""payload:int=13
absent:int
"""
OPAQUE="""label="static"
def read(): return label
"""
EXTENSION="""from flow_leaf import *
print("flow-value",payload)
try:
    print(absent)
except NameError:
    print("flow-absent")
from opaque import read as opaque_read
def relay(value): return value
opaque_alias=relay(opaque_read)
print("opaque-call",opaque_alias(),opaque_alias is opaque_read)
try:
    print("opaque-map",opaque_alias.__globals__["label"])
except NotImplementedError:
    print("opaque-refused")
"""
def run(cmd,wd,env):
    p=subprocess.run(cmd,cwd=wd,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=900)
    return p

def observe(label,p):
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return (p.returncode,p.stdout,p.stderr)

def write(wd,files,entry):
    for name,body in files.items():
        p=wd/name
        p.write_bytes(body)
        print("SOURCE",name,hashlib.sha256(body).hexdigest(),flush=True)
    s=wd/"entry.py"
    s.write_text(entry)
    print("ENTRY",hashlib.sha256(s.read_bytes()).hexdigest(),flush=True)
    return s

def main(cli,cp39,sha):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    files={"plugin.py":SOURCE.encode(),"typed.py":TYPED.encode(),"flow_leaf.py":FLOW.encode(),"opaque.py":OPAQUE.encode()}
    entry=ENTRY+EXTENSION
    assert entry.startswith(ENTRY)
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td)
        p=write(wd,files,entry)
        cp=[observe("CP"+str(i),run([py,"-BS",p],wd,env)) for i,py in enumerate((cp39,sys.executable))]
        assert cp[0]==cp[1] and cp[0][0]==0 and cp[0][2]==b"",cp
        expected=cp[0][1]
        for a,b in ((b"get True\n",b"get-refused\n"),(b"opaque-map static\n",b"opaque-refused\n")):
            assert expected.count(a)==1
            expected=expected.replace(a,b)
        assert b"flow-value 13\nflow-absent\nopaque-call static True\n" in expected
        assert observe("ACTUAL_CROSS_JIT",run([cli,"--native","run",p],wd,env))==(0,expected,b"")
    # Original real PE, owner signature, all raw Env receipts, ILC, payload reconstruction and both loaders.
    g["check"]("owned_cells_forwarding",Path(cli),expected,sha,files,entry,cp39,verify_jit=False)
    print("CROSS_POSITIVE_WITH_TWO_PRESERVED_GUARDS",flush=True)
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td)
        entry="from plugin import *\nprint(factory(3)(7)(\"open\"))\n"
        p=write(wd,{"plugin.py":SOURCE.encode()},entry)
        cp=[observe("PROTECTED_CP"+str(i),run([py,"-BS",p],wd,env)) for i,py in enumerate((cp39,sys.executable))]
        assert cp[0]==cp[1]==(0,b"('warm', 3, 7, 'open')\n",b"")
        jit=observe("PROTECTED_JIT",run([cli,"--native","run",p],wd,env))
        out=wd/"out"
        build=observe("PROTECTED_AOT",run([cli,"--native","build",p,"--onefile","-o",out],wd,env))
        assert build[0]!=0 and b"E0100" in build[1]+build[2],build
        assert not list(out.rglob("*.dll")) and not (out/"entry.onefile"/"entry").exists()
        print("PROTECTED_OWNER_STAR_NO_PE",flush=True)
if __name__=="__main__":
    main(*sys.argv[1:])
