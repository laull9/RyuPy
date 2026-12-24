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
    elif b'NullHandler' in expected[2]:
        assert b'NullHandler' in observed[2],label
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
    if sdk != "10.0.404":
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
            if ins["opcode"]=="0x72" and ins.get("string")=="logging":
                imports.append((m["token"],i,[(q.get("opcode"),q.get("target",{}).get("owner"),q.get("target",{}).get("name")) for q in seq[i+1:i+8]]))
    assert any(row[2][0] == ("0x28", "RyuPy.Runtime.PyModules", "Import") for row in imports),label
    assert not any(m["environment_reason"]=="explicit-instance" for m in rows.values())
    print("ACTUAL_LOGGING_IMPORT_SITES",label,[row for row in imports if row[2][0] == ("0x28", "RyuPy.Runtime.PyModules", "Import")],flush=True)


# 真实应用中常见两条独立路径：导入时注册无输出处理器的库，以及主动静默有名字的后台任务。
LIBRARY = """import logging
logger = logging.getLogger("records.loader")
silent = logging.NullHandler()
logger.addHandler(silent)
def load(records):
    count=0
    for row in records:
        if not row:
            logger.warning("discarded row %s", count)
        else:
            count+=1
    return count
"""
LIBRARY_ENTRY = """import logging
import io
import records
print("count",records.load([1,0,2,0]))
print("identity",records.logger is logging.getLogger("records.loader"),records.logger.handlers[0] is records.silent)
sink=io.StringIO()
logging.basicConfig(stream=sink,level=logging.INFO,format="%(name)s:%(message)s")
records.load([1,0,2])
print("parent output",sink.getvalue().strip())
records.logger.removeHandler(records.silent)
records.logger.removeHandler(records.silent)
print("removed",len(records.logger.handlers))
"""
WORKER = """import logging
logger=logging.getLogger("queue.worker")
def process(tasks):
    for task in tasks:
        if task < 0:
            logger.warning("retry %s", task)
        else:
            logger.info("done %s", task)
"""
WORKER_ENTRY = """import logging
import io
import worker
parent=logging.getLogger("queue")
print("late parent",worker.logger.parent is parent)
sink=io.StringIO()
handler=logging.StreamHandler(sink)
handler.setLevel(logging.ERROR)
parent.addHandler(handler)
parent.propagate=False
sentinel=logging.NullHandler()
worker.logger.addHandler(sentinel)
worker.logger.setLevel(logging.DEBUG)
worker.process([1,-2])
print("first",sink.getvalue()=="")
handler.setLevel(logging.INFO)
worker.process([3,-4])
print("second",sink.getvalue().splitlines())
worker.logger.propagate=False
worker.process([5,-6])
print("quiet still",sink.getvalue().splitlines())
worker.logger.removeHandler(sentinel)
logging.lastResort=logging.NullHandler()
worker.process([-7])
print("fallback quiet")
"""
CONTROL = """import logging
import io
import worker
parent=logging.getLogger("queue")
print("parent",worker.logger.parent is parent,parent.parent is logging.root)
sink=io.StringIO()
handler=logging.StreamHandler(sink)
handler.setLevel(logging.INFO)
parent.addHandler(handler)
parent.propagate=False
worker.logger.setLevel(logging.DEBUG)
worker.process([3,-4])
print("logs",sink.getvalue().splitlines())
handler.setLevel(logging.ERROR)
worker.process([5,-6])
print("filter",sink.getvalue().splitlines())
worker.logger.propagate=False
worker.process([-7])
print("default fallback",type(logging.lastResort) is logging._StderrHandler,isinstance(logging.lastResort,logging.StreamHandler),issubclass(logging._StderrHandler,logging.StreamHandler))
logging.lastResort=None
logging.raiseExceptions=False
worker.process([-8])
print("suppressed")
"""
IDENTITY = """import logging
class Never:
    def __str__(self):
        raise RuntimeError("formatted")
n=logging.NullHandler()
print("types",type(n) is logging.NullHandler,n.__class__ is logging.NullHandler,isinstance(n,logging.Handler),isinstance(n,logging.StreamHandler),issubclass(logging.NullHandler,logging.Handler))
print("mro",logging.NullHandler.__mro__== (logging.NullHandler,logging.Handler,logging.Filterer,object))
print("defaults",n.level,n.lock,n.formatter,n.filters,n.get_name())
n.setLevel("ERROR")
n.set_name("quiet")
print("state",n.level,n.name,n.get_name(),n.createLock(),n.lock,n.acquire(),n.release(),n.handle(None),n.emit(None),n.flush())
logger=logging.getLogger("private")
logger.setLevel(logging.DEBUG)
logger.propagate=False
logger.addHandler(n)
logger.addHandler(n)
logger.warning(Never())
logger.error(Never())
print("live",logger.handlers[0] is n,len(logger.handlers),n.close())
print("handler family",isinstance(logging.StreamHandler(),logging.Handler),issubclass(logging.StreamHandler,logging.Handler))
"""
SUBCLASS = """import logging
import io
class Capturing(logging.StreamHandler):
    def emit(self,record):
        self.stream.write("custom "+record.getMessage()+"\\n")
sink=io.StringIO()
h=Capturing(sink)
logger=logging.getLogger("capture")
logger.propagate=False
logger.setLevel(logging.INFO)
logger.addHandler(h)
logger.info("job %s","done")
print("custom",sink.getvalue().strip(),isinstance(h,logging.Handler))
"""


def trial(label, cli, cp39, runtime_sha, files, source):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root=Path(temp)
        src=root/"original"
        src.mkdir()
        entry=src/"entry.py"
        entry.write_text(source,encoding="utf8")
        for name,body in files.items():
            (src/name).write_text(body,encoding="utf8")
        print("SOURCE_BYTES",label,{p.name:digest(p) for p in src.iterdir()},flush=True)
        cp312=observe([sys.executable,"-BS",entry],src,env,None,label+" CP312")
        if label=="null_private_312":
            assert digest(entry)=="1bee358460b3d3b4ff2a59c8a1a24588071f835eaa0705676ca2f22bfc7b6fb2"
            py39=observe([cp39,"-BS",entry],src,env,None,label+" CP39")
            assert py39[0]==1 and py39[1]==cp312[1].split(b"closed True True")[0],py39
            assert b"AttributeError: 'NullHandler' object has no attribute '_closed'" in py39[2],py39
            print("VERSION_SPECIFIC_PRIVATE_CLOSED_BOUNDARY",flush=True)
        else:
            observe([cp39,"-BS",entry],src,env,cp312,label+" CP39")
        assert cp312[0]==0,label
        jit=observe([cli,"--native","run",entry],src,env,None,label+" JIT")
        if label=="unverified_guard":
            assert cp312==(0,b"construct Handler\nconstruct Filterer\ndecoy False\ndecoy invoked\n",b""),cp312
            assert jit==(0,b"guard Handler\nguard Filterer\ndecoy False\ndecoy rejected\n",b""),jit
        elif label=="user_subclass":
            assert jit[0]==1 and jit[1]==b"" and b"runtime bases currently require an ordinary user class" in jit[2],jit
        else:
            assert jit==cp312,(label,jit,cp312)
        dest=src/"out"
        build=subprocess.run([cli,"--native","build",entry,"--onefile","-o",dest],
            cwd=src,env=env,capture_output=True,timeout=900)
        print(label,"BUILD",build.returncode,build.stdout[-8000:],build.stderr[-8000:],flush=True)
        if build.returncode:
            assert re.search(rb"E\d{4}",build.stdout+build.stderr),(label,build.returncode)
            assert not list(dest.rglob("*.dll")) and not (dest/"entry.onefile"/"entry").exists()
            print(label,"STATIC_REJECTION_NO_PE",flush=True)
            raise AssertionError("expected physical old/new runtime boundary, not a new static rejection")
            return
        assert entry.read_text(encoding="utf8")==source
        assert all((src/name).read_text(encoding="utf8")==body for name,body in files.items())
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
        if label=="unverified_guard":
            assert native==jit, (label,native,jit)
        elif label=="user_subclass":
            assert native[0]==1 and native[1]==b"" and b"runtime bases currently require an ordinary user class" in native[2],native
        else:
            assert native==cp312,(label,native,cp312)
        audit(binary,root,cwd,clean,native,label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]

PRIVATE_312 = "# 真正的 NullHandler 与父层传播、类型身份、活动实例状态。\nimport logging\nimport io\n\nclass Poison:\n    def __str__(self):\n        raise RuntimeError(\"unexpected format\")\n    def filter(self, record):\n        raise RuntimeError(\"unexpected filter\")\n\nhandler = logging.NullHandler(level=\"ERROR\")\nsilent = logging.getLogger(\"quiet.child\")\nsilent.setLevel(logging.DEBUG)\nsilent.propagate = False\nsilent.addHandler(handler)\nsilent.addHandler(handler)\nhandler.filters.append(Poison())\nhandler.setFormatter(Poison())\nsilent.warning(Poison())\nsilent.error(Poison())\nprint(\"type\", type(handler) is logging.NullHandler, handler.__class__ is logging.NullHandler,\n      isinstance(handler, logging.Filterer), isinstance(handler, logging.Handler), not isinstance(handler, logging.StreamHandler))\nprint(\"mro\", logging.NullHandler.__mro__ == (logging.NullHandler, logging.Handler, logging.Filterer, object))\nprint(\"filters\", len(handler.filters), handler.filters is handler.filters, handler.filters is not logging.NullHandler().filters)\nprint(\"level\", handler.level, handler.get_name(), handler.lock, len(silent.handlers))\nhandler.name = \"quiet\"\nprint(\"name\", handler.get_name(), handler.createLock(), handler.acquire(), handler.release(),\n      handler.handle(Poison()), handler.emit(Poison()), handler.flush(), handler.lock)\nhandler.close()\nprint(\"closed\", handler._closed, silent.handlers[0] is handler)\nparent = logging.getLogger(\"quiet\")\nout = io.StringIO()\nstream = logging.StreamHandler(out)\nparent.addHandler(stream)\nparent.propagate = False\nsilent.propagate = True\nsilent.warning(\"visible %s\", \"event\")\nprint(\"propagated\", out.getvalue().strip(), silent.parent is parent)\nprint(\"stream types\", type(stream) is logging.StreamHandler, issubclass(type(stream), logging.Handler),\n      isinstance(silent, logging.Filterer), type(logging.root) is logging.RootLogger)\nsilent.propagate = False\nsilent.removeHandler(handler)\nold = logging.lastResort\nlogging.lastResort = logging.NullHandler()\nsilent.error(Poison())\nlogging.lastResort = old\nprint(\"removed\", len(silent.handlers))\n"

GUARD = """import logging
for factory,label in ((logging.Handler,"Handler"),(logging.Filterer,"Filterer")):
    try:
        obj=factory()
    except NotImplementedError:
        print("guard",label)
    else:
        print("construct",label)
class NullHandler:
    level=0
    def handle(self,record):
        print("decoy invoked")
obj=NullHandler()
print("decoy",isinstance(obj,logging.Handler))
logger=logging.getLogger("guard")
logger.propagate=False
logger.setLevel(logging.DEBUG)
try:
    logger.addHandler(obj)
except TypeError:
    print("decoy rejected")
else:
    logger.error("event")
"""

if __name__=="__main__":
    cli,cp39,sha=sys.argv[1:]
    for label,files,source in [
        ("stream_control",{"worker.py":WORKER},CONTROL),
        ("library_quiet",{"records.py":LIBRARY},LIBRARY_ENTRY),
        ("worker_quiet",{"worker.py":WORKER},WORKER_ENTRY),
        ("null_identity",{},IDENTITY),
        ("user_subclass",{},SUBCLASS),
        ("null_private_312",{},PRIVATE_312),
        ("null_extended",{},(Path(__file__).resolve().parents[2]/"tests/e2e/phase3/m3_7_logging_null_handler.py").read_text(encoding="utf8")),
        ("unverified_guard",{},GUARD),
    ]:
        trial(label,Path(cli),cp39,sha,files,source)
    print("EXACT_NULL_HANDLER_REAL_ACCEPTANCE",flush=True)
