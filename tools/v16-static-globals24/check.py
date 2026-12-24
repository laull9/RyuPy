"""Read-only native direct globals publication boundary diagnostic."""
import hashlib
import json
import os
from pathlib import Path
import urllib.request
import zipfile
import io
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def audit(binary, root, cwd, clean, expected, label):
    trace = root / "ld"
    trace.mkdir()
    logging = dict(clean, LD_DEBUG="files", LD_DEBUG_OUTPUT=str(trace / "open"))
    observed=observe([binary], cwd, logging, None, label + "-audit")
    assert observed[:2] == expected[:2], label
    if expected[0] == 0:
        assert observed==expected,label
    else:
        assert observed[2].splitlines()[-1:] == expected[2].splitlines()[-1:],label
    logs = sorted(trace.glob("open.*"))
    data = b"".join(p.read_bytes() for p in logs)
    if not data or b"transferring control:" not in data:
        raise AssertionError("missing host loader receipts")
    for token in (b"libpython", b"ryupy.cpython", b"libcoreclr", b"libhostfxr"):
        if token in data.lower():
            raise AssertionError(("unexpected dynamically loaded runtime", token))
    print(label, "loader", len(logs), hashlib.sha256(data).hexdigest(), flush=True)

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def signature(p):
    return (p.returncode,p.stdout,p.stderr)

def observe(cmd, work, env, expected, label):
    p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    print(label, p.returncode, p.stdout, p.stderr, flush=True)
    if expected is not None:
        assert signature(p) == expected, label
    return signature(p)

def provenance(dest, binary, runtime_sha, label, names):
    build = (dest / "entry.build").resolve(strict=True)
    attempt, = build.glob("attempt-*")
    attempt = attempt.resolve(strict=True)
    if attempt.parent != build:
        raise AssertionError("attempt escaped build root")
    project, = attempt.rglob("Host.csproj")
    host = project.parent
    xml = ET.parse(project)
    name = xml.findtext("./PropertyGroup/AssemblyName") or ""
    if not name.startswith("RyuPyAotHost_") or xml.findtext("./PropertyGroup/PublishAot") != "true":
        raise AssertionError("unexpected publish host")
    refs = xml.findall("./ItemGroup/Reference/HintPath")
    targets = {Path(n.text).name: Path(n.text).resolve(strict=True) for n in refs}
    if len(refs) != 2 or set(targets) != {"entry.dll", "RyuPy.Runtime.dll"}:
        raise AssertionError(("unexpected host references", targets))
    if any(not p.is_relative_to(attempt) for p in targets.values()):
        raise AssertionError("managed reference escaped build attempt")
    verify_register(targets["entry.dll"], dest / "entry.dist" / "ryupy-artifact.json", label, names)
    if digest(targets["RyuPy.Runtime.dll"]) != runtime_sha:
        raise AssertionError("staged runtime differs from the matching CLI build")
    rsp, = attempt.rglob("*.ilc.rsp")
    host_dll = name + ".dll"
    inputs = {}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg = line.strip()
        ref = arg.startswith("-r:")
        candidate = Path(arg.removeprefix("-r:").strip('"'))
        key = candidate.name
        if key.lower() == "ryupy.cpython.dll" or "libpython" in key.lower():
            raise AssertionError("unexpected CPython input to ILC")
        if key not in targets and key != host_dll:
            continue
        if key in inputs or ref != (key in targets):
            raise AssertionError(("duplicate or misclassified ILC input", key))
        path = (host / candidate).resolve(strict=True)
        if not path.is_relative_to(attempt):
            raise AssertionError(("ILC input escaped build attempt", path))
        sha = digest(path)
        if key in targets and sha != digest(targets[key]):
            raise AssertionError(("ILC reference is not the staged input", key))
        inputs[key] = {"path": str(path.relative_to(attempt)), "sha256": sha}
    if inputs.keys() != {*targets, host_dll}:
        raise AssertionError(("incomplete actual ILC inputs", inputs))
    sdk = (host / "sdk.version").read_text(encoding="utf-8-sig").strip()
    if sdk != "10.0.403":
        raise AssertionError(("publish SDK changed", sdk))
    elf_sha = digest(binary)
    if digest(host.parent / "publish" / name) != elf_sha:
        raise AssertionError("published ELF differs from distribution")
    return {
        "attempt": attempt.name, "sdk": sdk, "project_sha256": digest(project),
        "response_sha256": digest(rsp), "embedded_runtime_sha256": runtime_sha,
        "elf_sha256": elf_sha, "inputs": inputs
    }



def verify_payload(dist, outer, replay, env):
    """Recreate the Linux RYUPYOF1 archive and check its exact Brotli bytes in the launcher."""
    if dist.is_symlink() or not dist.is_dir() or outer.is_symlink() or not outer.is_file():
        raise AssertionError("not a plain publication")
    nodes = sorted(dist.rglob("*"), key=lambda p: p.relative_to(dist).as_posix().encode())
    if not 1 <= len(nodes) <= 100 or not (dist / "entry").is_file():
        raise AssertionError("unexpected inner tree")
    replay.mkdir()
    raw = replay / "payload.raw"
    with raw.open("xb") as stream:
        stream.write(b"RYUPYOF1")
        stream.write(struct.pack("<I", 5) + b"entry")
        stream.write(struct.pack("<I", len(nodes)))
        for path in nodes:
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise AssertionError(path)
            if path.suffix.lower() in {".py", ".pyc", ".pyo"} or "libpython" in path.name.lower():
                raise AssertionError(path)
            name = path.relative_to(dist).as_posix().encode()
            stream.write(struct.pack("<I", len(name)) + name)
            data = path.read_bytes() if path.is_file() else b""
            stream.write(struct.pack("<BIQ", int(path.is_file()), path.stat().st_mode & 0o777, len(data)))
            stream.write(data)
        stream.write(b"ENDOF001")
    pack = Path(__file__).resolve().parents[2] / "runtime" / "RyuPy.OneFile"
    for name in ("Pack.cs", "Pack.csproj"):
        shutil.copyfile(pack / name, replay / name)
    subprocess.run(["dotnet", "run", "--project", "Pack.csproj", "-c", "Release",
                    "-p:BaseIntermediateOutputPath=obj-pack/", "-p:ImportDirectoryBuildProps=false",
                    "-p:ImportDirectoryBuildTargets=false"], cwd=replay, env=env, check=True, timeout=180)
    br = replay / "payload.br"
    payload = br.read_bytes()
    if not payload or outer.read_bytes().count(payload) != 1:
        raise AssertionError("the reconstructed compressed payload was not unique in the OneFile ELF")
    return {"archive_sha256": digest(raw), "brotli_sha256": digest(br),
            "launcher_sha256": digest(outer), "nodes": len(nodes)}



def verify_register(pe, manifest_file, label, names):
    BASE=Path(__file__).resolve().parents[2]
    CP312=sys.executable
    data=json.loads(manifest_file.read_bytes())
    rows={m["name"]:m for m in data["modules"]}
    assert len(rows)==len(data["modules"]) and set(rows)==names
    assert set(x["module_name"] for x in data["sources"])==names
    chosen={name:rec["environment_reason"] for name,rec in rows.items() if rec["getter"] is None}
    for name,rec in rows.items():
        if name in chosen:
            assert rec["setter"] is None and rec["exports"]==[]
        else:
            assert isinstance(rec["getter"],dict) and isinstance(rec["setter"],dict), (name,rec)
    decoder=BASE/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    proc=subprocess.run([CP312,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
    assert proc.returncode==0,proc.stderr[-500:]
    decoded=json.loads(proc.stdout)
    assert decoded["sha256"]==hashlib.sha256(pe.read_bytes()).hexdigest()
    methods={m["token"]:m for m in decoded["methods"]}
    cold,=[m for m in methods.values() if m["method"]["name"]=="__init_functions"]
    ixs=cold["body"]["instructions"]; regs={}; inits=set()
    for i,ins in enumerate(ixs):
        ref=ins.get("target",{})
        if ins["opcode"]!="0x28" or ref.get("owner")!="RyuPy.Runtime.PyModules" or not ref.get("name","").startswith("Register"): continue
        name=ref["name"]; assert name in ("RegisterSourceLocated","RegisterRetryAwareSourceLocated","RegisterCallableRetrySourceLocated","RegisterInstanceSourceLocated"),name
        legacy=name!="RegisterInstanceSourceLocated";start=i-(16 if legacy else 9);assert start>=0
        assert ixs[start]["opcode"]=="0x72"
        mod=ixs[start]["string"];assert mod not in regs and mod in rows
        vals=(7 if legacy else 6); targets=[]
        for k,delegate in enumerate(("PyModuleInit","PyModuleGet","PyModuleSet") if legacy else ("PyModuleExecute",)):
            nil,fp,ctor=ixs[start+vals+3*k:start+vals+3*k+3]
            assert nil["opcode"]=="0x14" and fp["opcode"]=="0xfe06" and fp["token"] in methods
            assert ctor["opcode"]=="0x73" and ctor["target"]["owner"]=="RyuPy.Runtime."+delegate and ctor["target"]["name"]==".ctor"
            target=methods[fp["token"]];assert target["flags"]&0x10 and target["body"] is not None
            targets.append((fp["token"],target["method"]["name"],target["method"]["signature_hex"]))
        if legacy:
            assert targets[0][2]=="000001",targets
        else:
            # RyuPy emits CLASS + TypeRef System.Object (not the shorter ELEMENT_TYPE_OBJECT).
            bs=bytes.fromhex(targets[0][2]); assert bs[:4]==bytes.fromhex("00010112")
            data=bs[4:]; assert len(data)==1 and data[0]<128 and data[0]&3==1
            original=sys.argv; sys.argv=[str(decoder.with_name("pe_metadata.py")),str(pe)]
            try: md=runpy.run_path(sys.argv[0])
            finally: sys.argv=original
            tables,string=md["tables"],md["string"];rid=data[0]>>2
            assert 1<=rid<=len(tables[1]);resolution,nt,ns=tables[1][rid-1]
            assert (string(ns),string(nt))==("System","Object") and resolution&3==2
            ar=resolution>>2;assert 1<=ar<=len(tables[35])
            assert string(tables[35][ar-1][6])=="System.Runtime"
        assert targets[0][0] not in inits;inits.add(targets[0][0])
        assert legacy == (mod not in chosen), (label,mod,legacy,chosen)
        assert rows[mod]["init"]["name"]==targets[0][1],(mod,rows[mod],targets[0])
        regs[mod]={"register":name,"target":targets[0],"all_delegates":targets}
    assert set(regs)==set(rows),regs

    for mod in sorted(rows):
        print("ACTUAL_OWNER_PLAN",label,mod,rows[mod]["environment_reason"],regs[mod],flush=True)

    assert not any(m["environment_reason"]=="explicit-instance" for m in rows.values())
    if label=="known_owner":
        print("EXPECTED_VS_ACTUAL_PLAN",label,chosen=={"origin":"ordinary-reflected-namespace"},chosen,flush=True)
        print("TYPED_CONTROL_REAL",regs["typed"]["register"],any(m["body"] and m["method"]["name"].endswith("_bump") and
                   m["method"]["signature_hex"]=="00010a0a" for m in methods.values()),flush=True)
    elif label in ("opaque_alias","factory","decorated"):
        print("EXPECTED_VS_ACTUAL_PLAN",label,not chosen,chosen,flush=True)
    # 真实Legacy get/set委托读写实际静态字段，而非根据module名字猜测字典归属。
    for mod,reg in regs.items():
        if reg["register"]=="RegisterInstanceSourceLocated":continue
        get=methods[reg["all_delegates"][1][0]]
        set_=methods[reg["all_delegates"][2][0]]
        for name,m in (("get",get),("set",set_)):
            seq=m["body"]["instructions"]
            hits=[(i,ins.get("opcode"),ins.get("field_token"),ins.get("target"),ins.get("string"))
                  for i,ins in enumerate(seq) if ins["opcode"] in ("0x7e","0x80","0x72")]
            print("ACTUAL_LEGACY_SLOT_ACCESS",label,mod,name,m["token"],hits,flush=True)
    receipts=[]
    for m in methods.values():
        if not m["body"]:continue
        selected=[]
        for i,ins in enumerate(m["body"]["instructions"]):
            t=ins.get("target",{})
            if ins["opcode"] in ("0x7e","0x80"):
                if len(selected)<40:selected.append((i,ins["opcode"],ins.get("field_token")))
            elif ins["opcode"] in ("0x28","0x73") and t.get("name") in (
                "LoadName","StoreName","CallValue0","CallValue1","CallCapturedMethod0","CreateOwnedFunction",
                "CreateOwnedFunctionWithClosureReceipt","CaptureDefinitionContext","FunctionDefinitionWithSource",
                "RegisterSourceLocated","RegisterInstanceSourceLocated","CellGetFree","CellSetFree"):
                selected.append((i,t.get("owner"),t.get("name")))
        if selected and (m is cold or any(x in m["method"]["name"] for x in ("observe","read","wrapper","wrapped","make","factory","decorate","target","callback","bump"))):
            receipts.append((m["token"],m["method"]["name"],m["method"]["signature_hex"],selected))
    print("ACTUAL_FUNCTION_STORAGE_AND_FACTORY_SITES",label,receipts,flush=True)

KNOWN_ORIGIN = """label="first"
def target():
    return "old"
def read():
    return label
def observe():
    return label,target()
"""
TYPED = """def bump(value:int)->int:
    return value+1
"""
KNOWN = """import origin
from origin import target as saved,observe,read
from typed import bump
def replacement():
    return "new"
g=observe.__globals__
print("owner",g is origin.__dict__,g is read.__globals__,g is observe.__globals__,bump(41))
observe.__module__="decoy"
print("module-metadata",observe.__module__,g is observe.__globals__)
print("before",observe(),saved(),read())
g["label"]="second"
g["target"]=replacement
print("dict-write",observe(),saved(),origin.target is replacement,read())
origin.label="third"
origin.target=saved
print("module-write",g["label"],g["target"] is saved,observe())
g["extra"]=22
print("add",origin.extra)
del g["target"]
try:
    observe()
except NameError:
    print("deleted", "target" not in g)
g["target"]=saved
print("restore",observe(),saved())
try:
    observe.__globals__={}
except AttributeError:
    print("readonly")
"""
OPAQUE_ORIGIN = """label="first"
def read():
    return label
"""
OPAQUE = """from origin import read
def relay(value):
    return value
class Pretend:
    def __init__(self):
        self.__globals__={"label":"decoy"}
p=Pretend()
print("ordinary attr",p.__globals__["label"])
alias=relay(read)
read.__module__="decoy"
print("callable",alias is read,alias(),alias.__module__)
g=alias.__globals__
g["label"]="changed"
print("live",read(),alias(),g is alias.__globals__)
"""
FACTORY_ORIGIN = """label="warm"
def factory(prefix):
    count=0
    def report(event):
        nonlocal count
        count=count+1
        return label,prefix,event,count
    return report
"""
FACTORY = """from origin import factory
one=factory("orders")
two=factory("audit")
print("events",one("open"),two("open"),one("tick"))
print("cells",one.__closure__ is one.__closure__,one.__closure__[0] is not two.__closure__[0])
g=one.__globals__
print("owner",g is two.__globals__,g is one.__globals__)
g["label"]="cool"
print("mutated",one("close"),two("close"))
"""
WRAPPERS = """from functools import wraps
word="source"
def decorate(original):
    @wraps(original)
    def wrapper(value):
        return word,original(value)
    return wrapper
"""
DECORATED = """import wrappers
from wrappers import decorate
entry_marker="entry"
@decorate
def callback(value):
    return entry_marker,value
print("event",callback(7),callback.__module__,callback.__wrapped__.__module__)
print("closure",callback.__closure__[0] is callback.__closure__[0],callback.__closure__[0].cell_contents is callback.__wrapped__)
g=callback.__globals__
print("definition-owner",g is wrappers.__dict__,g is not callback.__wrapped__.__globals__)
g["word"]="changed"
print("live",callback(8),wrappers.word)
"""
LEDGER = """epoch=0
saved=None
"""
RECOVERY_ORIGIN = """import ledger
marker="old" if ledger.epoch==0 else "new"
def factory(tag):
    def read():
        return marker,tag
    return read
callback=factory("owner")
if ledger.epoch==0:
    ledger.saved=callback
    ledger.epoch=1
    raise ValueError("transient")
"""
RECOVERY = """import ledger
try:
    import origin
except ValueError:
    print("first",ledger.epoch)
old=ledger.saved
print("old",old(),old.__closure__ is old.__closure__)
try:
    before=old.__globals__
except NotImplementedError:
    print("old-map-refused")
else:
    print("old-map",before["marker"])
try:
    import origin
except NotImplementedError:
    print("retry-refused",old())
else:
    fresh=origin.callback
    print("retry",old is not fresh,old(),fresh())
    try:
        g=fresh.__globals__
    except NotImplementedError:
        print("fresh-map-refused")
    else:
        print("independent",before is not g)
        before["marker"]="restored"
        print("live",old(),fresh())
"""
def trial(label,cli,cp39,runtime_sha,files,source):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root=Path(temp);src=root/"original";src.mkdir()
        entry=src/"entry.py";entry.write_text(source,encoding="utf8")
        for name,body in files.items():(src/name).write_text(body,encoding="utf8")
        print("SOURCE_BYTES",label,{p.name:digest(p) for p in src.iterdir()},flush=True)
        cp312=observe([sys.executable,"-BS",entry],src,env,None,label+" CP312")
        cp39out=observe([cp39,"-BS",entry],src,env,None,label+" CP39")
        assert cp312[0]==cp39out[0]==0,(label,cp312,cp39out)
        assert cp312==cp39out,(label,cp312,cp39out)
        jit=observe([cli,"--native","run",entry],src,env,None,label+" JIT")
        print("ACTUAL_JIT_CP_MATCH",label,jit==cp312,jit==cp39out,flush=True)
        dest=src/"out"
        build=subprocess.run([cli,"--native","build",entry,"--onefile","-o",dest],
            cwd=src,env=env,capture_output=True,timeout=900)
        print(label,"BUILD",build.returncode,build.stdout[-8000:],build.stderr[-8000:],flush=True)
        if build.returncode:
            assert re.search(rb"E\d{4}",build.stdout+build.stderr),build.returncode
            assert not list(dest.rglob("*.dll")) and not (dest/"entry.onefile"/"entry").exists()
            print(label,"STATIC_REJECTION_NO_PE",flush=True)
            return
        assert entry.read_bytes()==source.encode("utf8")
        assert all((src/n).read_bytes()==s.encode("utf8") for n,s in files.items())
        receipt=provenance(dest,dest/"entry.dist"/"entry",runtime_sha,label,{"__main__"}|{Path(n).stem for n in files})
        dist=dest/"entry.dist"
        manifest=json.loads((dist/"ryupy-artifact.json").read_bytes())
        assert (manifest["kind"],manifest["target"]["rid"])==("ryupy-native-aot-artifact","linux-x64")
        bundle=dest/"entry.onefile"
        assert not bundle.is_symlink() and list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print(label,"OneFile provenance",json.dumps(receipt,sort_keys=True),flush=True)
        moved=root/"新 位置";moved.mkdir()
        binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src)
        assert not src.exists() and list(moved.iterdir())==[binary] and digest(binary)==receipt["launcher_sha256"]
        header=binary.read_bytes()[:20]
        assert header[:6]==b"\x7fELF\x02\x01" and header[18:20]==b"\x3e\x00"
        cwd=root/"empty";cwd.mkdir()
        scratch=root/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(cwd),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LC_ALL="C.UTF-8")
        native=observe([binary],cwd,clean,None,label+" OneFile")
        print("ACTUAL_MOVED_CP_MATCH",label,native==cp312,native==cp39out,"JIT_MOVED",jit==native,flush=True)
        audit(binary,root,cwd,clean,native,label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]


if __name__=="__main__":
    cli,cp39,sha=sys.argv[1:]
    for label,files,source in [
        ("known_owner",{"origin.py":KNOWN_ORIGIN,"typed.py":TYPED},KNOWN),
        ("opaque_alias",{"origin.py":OPAQUE_ORIGIN},OPAQUE),
        ("factory",{"origin.py":FACTORY_ORIGIN},FACTORY),
        ("decorated",{"wrappers.py":WRAPPERS},DECORATED),
        ("recovered",{"origin.py":RECOVERY_ORIGIN,"ledger.py":LEDGER},RECOVERY),
    ]:
        trial(label,Path(cli),cp39,sha,files,source)
    print("EXACT_V16_STATIC_GLOBAL_OWNERSHIP_DIAGNOSTIC_COMPLETE",flush=True)
