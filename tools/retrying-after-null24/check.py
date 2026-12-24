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
            if ins["opcode"]=="0x72" and ins.get("string")=="logging":
                imports.append((m["token"],i,[(q.get("opcode"),q.get("target",{}).get("owner"),q.get("target",{}).get("name")) for q in seq[i+1:i+8]]))
    assert any(row[2][0] == ("0x28", "RyuPy.Runtime.PyModules", "Import") for row in imports),label
    assert not any(m["environment_reason"]=="explicit-instance" for m in rows.values())
    print("ACTUAL_LOGGING_IMPORT_SITES",label,[row for row in imports if row[2][0] == ("0x28", "RyuPy.Runtime.PyModules", "Import")],flush=True)
    # 记录真实函数定义、调用方与签名，不凭第三方函数名授权变更。
    for m in methods.values():
        if not m["body"]: continue
        method=m["method"]
        if not any(part in method["name"] for part in ("wrapped_f", "_pick_logger", "__init__", "retry", "_call", "fetch")):
            continue
        call_receipts=[]
        for i,ins in enumerate(m["body"]["instructions"]):
            target=ins.get("target",{})
            if target.get("owner","").startswith("RyuPy.Runtime.") and ins["opcode"] in ("0x28","0x6f","0x73"):
                call_receipts.append((i,target["owner"],target.get("name")))
        print("ACTUAL_CALL_METADATA",m["token"],method["name"],method["signature_hex"],call_receipts,flush=True)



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


def traceback_sites(label, result, source_bytes):
    lines=source_bytes.decode("utf8").splitlines()
    for lineno in re.findall(rb'File "retrying.py", line (\d+)',result[2]):
        idx=int(lineno)
        assert 1<=idx<=len(lines),idx
        print("ACTUAL_UPSTREAM_FRAME",label,idx,lines[idx-1],flush=True)
        for offset in range(max(0,idx-3),min(len(lines),idx+2)):
            print("UPSTREAM_SOURCE",offset+1,lines[offset],flush=True)

def trial(cli, cp39, runtime_sha, original):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root=Path(temp)
        src=root/"original";src.mkdir()
        entry=src/"entry.py";entry.write_text(UPSTREAM_ENTRY,encoding="utf8")
        package=src/"retrying.py";package.write_bytes(original)
        print("SOURCE_BYTES real_retrying",digest(entry),digest(package),flush=True)
        expected=observe([sys.executable,"-BS",entry],src,env,None,"real_retrying CP312")
        observe([cp39,"-BS",entry],src,env,expected,"real_retrying CP39")
        assert expected==(0,b"event ready 2 fetch\nglobals True\nclosure True True\nwrapped fetch\n",b""),expected
        jit=observe([cli,"--native","run",entry],src,env,None,"real_retrying JIT")
        traceback_sites("JIT",jit,original)
        assert b"module 'logging' has no attribute 'NullHandler'" not in jit[2],jit
        dest=src/"out"
        build=subprocess.run([cli,"--native","build",entry,"--onefile","-o",dest],
            cwd=src,env=env,capture_output=True,timeout=900)
        print("real_retrying BUILD",build.returncode,build.stdout[-8000:],build.stderr[-8000:],flush=True)
        if build.returncode:
            assert re.search(rb"E\d{4}",build.stdout+build.stderr),build.returncode
            assert not list(dest.rglob("*.dll")) and not (dest/"entry.onefile"/"entry").exists()
            print("STATIC_REJECTION_NO_PE",flush=True)
            return
        assert entry.read_bytes()==UPSTREAM_ENTRY.encode("utf8") and package.read_bytes()==original
        receipt=provenance(dest,dest/"entry.dist"/"entry",runtime_sha,"real_retrying",{"__main__","retrying"})
        dist=dest/"entry.dist"
        manifest=json.loads((dist/"ryupy-artifact.json").read_bytes())
        assert (manifest["kind"],manifest["target"]["rid"])==("ryupy-native-aot-artifact","linux-x64")
        bundle=dest/"entry.onefile"
        assert not bundle.is_symlink() and list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print("real_retrying OneFile provenance",json.dumps(receipt,sort_keys=True),flush=True)
        moved=root/"新 位置";moved.mkdir()
        binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src)
        assert not src.exists() and list(moved.iterdir())==[binary] and digest(binary)==receipt["launcher_sha256"]
        header=binary.read_bytes()[:20]
        assert header[:6]==b"\x7fELF\x02\x01" and header[18:20]==b"\x3e\x00"
        cwd=root/"empty";cwd.mkdir()
        scratch=root/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(cwd),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LC_ALL="C.UTF-8")
        native=observe([binary],cwd,clean,None,"real_retrying OneFile")
        traceback_sites("OneFile",native,original)
        assert b"module 'logging' has no attribute 'NullHandler'" not in native[2],native
        print("ACTUAL_CP_PARITY",jit==expected,native==expected,flush=True)
        print("ACTUAL_JIT_AOT_PARITY",jit==native,flush=True)
        audit(binary,root,cwd,clean,native,"real_retrying")
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        print("UNCHANGED_LOCKED_UPSTREAM_NEXT_BOUNDARY_MEASURED",flush=True)

if __name__=="__main__":
    cli,cp39,sha=sys.argv[1:]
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
    trial(Path(cli),cp39,sha,original)
