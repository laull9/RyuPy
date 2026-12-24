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

    # Every program is ordinary native source; stdlib logging is not hidden as a CPython provider.
    imports=[]
    for m in methods.values():
        if not m["body"]: continue
        seq=m["body"]["instructions"]
        for i,ins in enumerate(seq):
            if ins["opcode"]=="0x72" and ins.get("string")=="sys":
                imports.append((m["token"],i,[(q.get("opcode"),q.get("target",{}).get("owner"),q.get("target",{}).get("name")) for q in seq[i+1:i+8]]))
    assert any(row[2][0] == ("0x28", "RyuPy.Runtime.PyModules", "Import") for row in imports),label
    assert not any(m["environment_reason"]=="explicit-instance" for m in rows.values())
    print("ACTUAL_SYS_IMPORT_SITES",label,[row for row in imports if row[2][0] == ("0x28", "RyuPy.Runtime.PyModules", "Import")],flush=True)
    # 真实catch/匹配/传播与生成器接收的MethodDef与指令位置，不从输出推断捕获。
    receipts=[]
    for m in methods.values():
        if not m["body"]: continue
        seq=m["body"]["instructions"]
        selected=[]
        for i,ins in enumerate(seq):
            target=ins.get("target",{})
            if ins["opcode"]=="0x28" and target.get("name") in (
                "EnterHandler","EnterHandlerGuard","LeaveHandler","PrepareExplicitRaise","TracebackReceive",
                "GeneratorTracebackReceive","TracebackHandled","Reraise","PushFrameWithOrigin"):
                selected.append((i,target.get("owner"),target.get("name")))
        if selected:
            receipts.append((m["token"],m["method"]["name"],m["method"]["signature_hex"],selected))
    print("ACTUAL_HANDLER_PE_RECEIPTS",label,receipts,flush=True)

IDLE = """import sys
a=sys.exc_info()
b=sys.exc_info()
print("idle",a==(None,None,None),b==a,a is not b)
for mode in (0,1):
    try:
        if mode==0:
            sys.exc_info(1)
        else:
            sys.exc_info(unexpected=1)
    except TypeError:
        print("bound",mode)
"""
OBSERVER = """import sys
def capture():
    return sys.exc_info()
def observe(expected):
    t,value,tb=capture()
    return (t is type(expected),value is expected,tb is expected.__traceback__,tb is not None)
def reraised():
    raise
"""
NESTED = """from observer import capture,observe,reraised
import sys
def fail():
    raise ValueError("outer")
try:
    fail()
except ValueError as outer:
    first=capture()
    print("outer",observe(outer),first is not capture(),first[2] is capture()[2])
    try:
        raise KeyError("inner")
    except KeyError as inner:
        print("inner",observe(inner),capture()[1] is not outer,inner.__context__ is outer)
    print("restored",observe(outer),capture()[2] is first[2])
    try:
        reraised()
    except ValueError as again:
        print("bare",again is outer,observe(again))
    print("outer-again",observe(outer))
print("idle",sys.exc_info()==(None,None,None))
"""
FINALLY = """import sys
def make():
    try:
        raise RuntimeError("finally")
    finally:
        kind,error,tb=sys.exc_info()
        print("pending",kind is RuntimeError,type(error) is kind,tb is error.__traceback__,tb is not None)
try:
    make()
except RuntimeError as caught:
    print("caught",sys.exc_info()[1] is caught,sys.exc_info()[2] is caught.__traceback__)
print("done",sys.exc_info()==(None,None,None))
"""
GENERATOR = """import sys
from observer import observe
def sequence():
    try:
        raise KeyError("generator")
    except KeyError as owned:
        yield observe(owned)
        yield observe(owned)
    yield sys.exc_info()==(None,None,None)
it=sequence()
try:
    raise ValueError("caller")
except ValueError as caller:
    print("first",next(it))
    print("caller",observe(caller))
print("second",next(it))
print("third",next(it))
print("idle",sys.exc_info()==(None,None,None))
"""
MUTATION = """import sys
try:
    raise ValueError("change")
except ValueError as e:
    before=sys.exc_info()
    e.__traceback__=None
    after=sys.exc_info()
    print("mutated",before[2] is not None,after[2] is None,after[2] is before[2],after[1] is e)
"""
MUTATION_CONTROL = """import sys
try:
    raise ValueError("change")
except ValueError as e:
    before=e.__traceback__
    e.__traceback__=None
    print("mutation",before is not None,e.__traceback__ is None)
"""
GROUP = """import sys
try:
    cls=ExceptionGroup
except NameError:
    print("group-unavailable")
else:
    try:
        raise cls("errors",[ValueError("value"),KeyError("key")])
    except BaseException as e:
        t,v,tb=sys.exc_info()
        print("group",t is type(e),v is e,tb is e.__traceback__,tb is not None)
"""
CONTROL = """import sys
def failing():
    raise ValueError("outer")
def reraised():
    raise
try:
    failing()
except ValueError as first:
    chain=first.__traceback__
    deep=chain.tb_next
    print("real tb",chain is first.__traceback__,deep is not None,
          chain.tb_frame.f_code.co_name,deep.tb_frame.f_code.co_name)
    try:
        raise KeyError("inner")
    except KeyError as second:
        print("links",second.__context__ is first,second.__traceback__ is not chain)
    try:
        reraised()
    except ValueError as again:
        print("restored",again is first,again.__traceback__ is first.__traceback__)
try:
    reraised()
except RuntimeError:
    print("idle raise")
def owned():
    try:
        raise ValueError("generator")
    except ValueError as e:
        yield e
        try:
            reraised()
        except ValueError as same:
            yield same is e
it=owned()
try:
    raise KeyError("caller")
except KeyError as caller:
    value=next(it)
    try:
        reraised()
    except KeyError as same:
        print("caller restored",same is caller,value.__traceback__ is not None)
print("generator restored",next(it))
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
        if label=="nested":
            assert cp39out[1]==cp312[1].replace(b"outer-again (True, True, True, True)",b"outer-again (True, True, False, True)"),(cp312,cp39out)
            assert cp39out[2]==cp312[2]==b""
        if label in ("nested","mutation","group"):
            assert cp312!=cp39out,(label,cp312,cp39out)
        if cp312!=cp39out:
            print("VERSION_SPECIFIC",label,cp39out,cp312,flush=True)
        jit=observe([cli,"--native","run",entry],src,env,None,label+" JIT")
        print("ACTUAL_JIT_CP_MATCH",label,jit==cp312,jit==cp39out,flush=True)
        if label in ("mutation","mutation_control"):
            assert jit[0]==1 and b"native exception traceback assignment is not supported" in jit[2],jit
        elif label=="group":
            assert jit[0]==1 and b"E0100" in jit[2] and b"ExceptionGroup" in jit[2],jit
        elif label=="real_retrying":
            assert b"module 'sys' has no attribute 'exc_info'" not in jit[2] and b"module 'logging' has no attribute 'NullHandler'" not in jit[2],jit
        else:
            assert jit==cp312,(label,jit,cp312)
        dest=src/"out"
        build=subprocess.run([cli,"--native","build",entry,"--onefile","-o",dest],
            cwd=src,env=env,capture_output=True,timeout=900)
        print(label,"BUILD",build.returncode,build.stdout[-8000:],build.stderr[-8000:],flush=True)
        if build.returncode:
            assert re.search(rb"E\d{4}",build.stdout+build.stderr),build.returncode
            assert not list(dest.rglob("*.dll")) and not (dest/"entry.onefile"/"entry").exists()
            print(label,"STATIC_REJECTION_NO_PE",flush=True)
            assert label=="group" and b"E0100" in build.stdout+build.stderr and b"ExceptionGroup" in build.stdout+build.stderr,label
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
        if label in ("mutation","mutation_control"):
            assert native[0]==1 and b"native exception traceback assignment is not supported" in native[2],native
        elif label=="real_retrying":
            assert b"module 'sys' has no attribute 'exc_info'" not in native[2] and b"module 'logging' has no attribute 'NullHandler'" not in native[2],native
            assert jit==native,(jit,native)
            print("LOCKED_UPSTREAM_AFTER_SYS_EXC_INFO",native,flush=True)
        else:
            assert native==cp312,(label,native,cp312)
        audit(binary,root,cwd,clean,native,label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]

UPSTREAM_ENTRY="""import retrying
attempts=0
@retrying.retry(stop_max_attempt_number=2,wait_fixed=0)
def fetch():
    global attempts
    attempts=attempts+1
    if attempts==1:
        raise ValueError("transient")
    return "ready"
print("event",fetch(),attempts,fetch.__name__)
print("globals",fetch.__globals__ is retrying.__dict__)
print("closure",fetch.__closure__ is not None,fetch.__closure__[0] is fetch.__closure__[0])
print("wrapped",fetch.__wrapped__.__name__)
"""


def locked_retrying():
    release=json.load(urllib.request.urlopen("https://pypi.org/pypi/retrying/1.4.2/json",timeout=60))
    wheel,=[v for v in release["urls"] if v["filename"]=="retrying-1.4.2-py3-none-any.whl"]
    expected="bbc004aeb542a74f3569aeddf42a2516efefcdaff90df0eb38fbfbf19f179f59"
    assert wheel["digests"]["sha256"]==expected
    body=urllib.request.urlopen(wheel["url"],timeout=60).read()
    assert hashlib.sha256(body).hexdigest()==expected
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        original=archive.read("retrying.py")
    assert hashlib.sha256(original).hexdigest()=="392f8177273e88b510abb63f7b42695c9e7c0cc72adaa97ba14a4376607112d8"
    print("PUBLIC_WHEEL",expected,"SOURCE_SHA",hashlib.sha256(original).hexdigest(),flush=True)
    return original.decode("utf8")

if __name__=="__main__":
    cli,cp39,sha=sys.argv[1:]
    for label,files,source in [
        ("stack_control",{},CONTROL),
        ("idle",{},IDLE),
        ("nested",{"observer.py":OBSERVER},NESTED),
        ("finally",{},FINALLY),
        ("generator",{"observer.py":OBSERVER},GENERATOR),
        ("mutation",{},MUTATION),
        ("mutation_control",{},MUTATION_CONTROL),
        ("group",{},GROUP),
        ("extended",{},(Path(__file__).resolve().parents[2]/"tests/e2e/phase3/m3_7_sys_exc_info.py").read_text(encoding="utf8")),
    ]:
        trial(label,Path(cli),cp39,sha,files,source)
    trial("real_retrying",Path(cli),cp39,sha,{"retrying.py":locked_retrying()},UPSTREAM_ENTRY)
    print("EXACT_SYS_EXC_INFO_REAL_ACCEPTANCE",flush=True)
