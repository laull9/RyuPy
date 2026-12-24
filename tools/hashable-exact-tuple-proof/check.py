"""只读 ABC 实际旧行为诊断；保留原始正负差分和真实发布证据。"""
import ast
import hashlib
import json
import os
from pathlib import Path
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
    output([binary], cwd, logging, expected, label + "-audit")
    logs = sorted(trace.glob("open.*"))
    data = b"".join(p.read_bytes() for p in logs)
    if data.count(b"transferring control:") != 2:
        raise AssertionError("missing host loader receipts")
    for token in (b"libpython", b"ryupy.cpython", b"libcoreclr", b"libhostfxr", b"libhostpolicy", b"libryupy_cpython"):
        if token in data.lower():
            raise AssertionError(("unexpected dynamically loaded runtime", token))
    print(label, "loader", len(logs), hashlib.sha256(data).hexdigest(), flush=True)

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def output(cmd, work, env, expected, label):
    p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    print(label, p.returncode, p.stdout, p.stderr, flush=True)
    if callable(expected):
        if not expected(p):
            raise AssertionError(label)
        return
    if (p.returncode, p.stdout, p.stderr) != (0, expected, b""):
        raise AssertionError(label)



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
    pack = Path.cwd() / "runtime" / "RyuPy.OneFile"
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


def run(cmd, cwd, env, timeout=150):
    return subprocess.run(cmd,cwd=cwd,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)

def verify_register(pe, manifest_file, label, names):
    manifest=json.loads(manifest_file.read_bytes())
    assert {m["name"] for m in manifest["modules"]}==names
    assert {s["module_name"] for s in manifest["sources"]}==names
    decoder=Path.cwd()/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    p=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
    assert p.returncode==0,p.stderr[-500:]
    d=json.loads(p.stdout);assert d["sha256"]==digest(pe)
    methods=[m for m in d["methods"] if m.get("body")]
    cold,=[m for m in methods if m["method"]["name"]=="__init_functions"]
    print("ACTUAL_ENTRY", label,cold["method"],flush=True)
    calls=[(m["method"]["name"],x.get("target",{})) for m in methods for x in m["body"].get("instructions",[]) if x.get("target",{}).get("owner","").startswith("RyuPy.Runtime.PyModules")]
    print("ACTUAL_MODULE_CALLS", label,calls[:40],flush=True)

def report(p,label):
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return p

def verify(label,cli,cp39,sha):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LANG="C.UTF-8",PYTHONHASHSEED="0")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        root=Path(tmp);src=root/"original";src.mkdir();entry=src/"entry.py";dest=src/"out"
        products={"core":"native_hashable_root","slots":"native_hashable_slots","cache":"native_hashable_cache","builtin":"native_hashable_builtins","layouts":"native_hashable_layouts","shadow":"native_hashable_root_identity","more":"native_hashable_additional_types"}
        file=Path.cwd()/"tests/e2e/stdlib"/(products[label]+".py") if label in products else Path(__file__).parent/(label+".py")
        source=file.read_text();entry.write_text(source)
        ambient=root/"ambient";ambient.mkdir()
        refs=[report(run([cp,"-BS",entry],ambient,env),"CP-"+label+"-"+str(cp)) for cp in (cp39,sys.executable)]
        assert all(p.returncode==0 and not p.stderr for p in refs),label
        if label=="old_underlying_native":
            assert refs[1].stdout==refs[0].stdout.replace(b"slice typeerror",b"slice ok"),label
        elif label=="boundary_versions":
            assert refs[0].stdout==b"slice False False\nmappingproxy False False\n",label
            assert refs[1].stdout==b"slice True True\nmappingproxy True True\n",label
        elif label=="slice_version":
            assert refs[0].stdout==b"slice False False\n" and refs[1].stdout==b"slice True True\n",label
        elif label=="abstract_version":
            assert refs[0].stdout==b"Can't instantiate abstract class Hashable with abstract method __hash__\nHashable() takes no arguments\nHashable() takes no arguments\n",label
            assert refs[1].stdout==b"Can't instantiate abstract class Hashable without an implementation for abstract method '__hash__'\nHashable() takes no arguments\nHashable() takes no arguments\n",label
        else:
            assert refs[0].stdout==refs[1].stdout,label
        expected=refs[0].stdout
        if label=="old_underlying_native":
            expected=refs[1].stdout.replace(b"dict_keys typeerror",b"dict_keys ok").replace(b"dict_items typeerror",b"dict_items ok")
        elif label in {"slice_version","abstract_version"}:
            expected=refs[1].stdout
        elif label=="boundary_proxy":
            expected=b"class False []\nproxy refused []\n"
        elif label=="boundary_tuple":
            expected=b"types True ParseResult\npoint True\ninstance refused\nclass refused\nurl True\ninstance refused\nclass refused\nexact True\n"
        elif label=="ordinary_dict":
            assert refs[0].stdout==b"mapping mappingproxy\nreadonly False\n",label
            expected=b"mapping dict\nwritable snapshot 42 False\n"
        unverified=b"NotImplementedError: Hashable relationship requires a verified local class or builtin type"
        meta=b"NotImplementedError: Hashable metaclass protocols are not supported"
        errors={
            "boundary_special":(b"",unverified),
            "boundary_versions":(b"slice True True\n",unverified),
            "boundary_virtual":(b"before False\n",meta),
            "boundary_meta":(b"",b"NotImplementedError: ABCMeta reflection is not supported"),
            "boundary_root_dict":(b"",b"NotImplementedError: Hashable class dictionary reflection is not supported"),
            "boundary_hook":(b"",meta),
            "boundary_root_mutation":(b"warm True\n",b"NotImplementedError: Hashable root mutation is not supported"),
            "boundary_derived":(b"",b"NotImplementedError: runtime bases currently require an ordinary user class; special classes and metaclass protocols are not supported"),
        }
        def require_expected(p):
            if label in errors:
                stdout,last=errors[label]
                assert (p.returncode,p.stdout,p.stderr.splitlines()[-1:])==(1,stdout,[last]),(label,p.returncode,p.stdout,p.stderr)
            else:
                assert (p.returncode,p.stdout,p.stderr)==(0,expected,b""),(label,p.stdout,p.stderr,expected)
        jit=report(run([cli,"--native","run",entry],ambient,env),label+"-native-JIT")
        require_expected(jit)
        build=report(run([cli,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=900),label+"-native-BUILD")
        if build.returncode:
            assert not list(dest.rglob("*.ilc.rsp")), "late build failure is not a static boundary"
            raise AssertionError(("unexpected build failure",label))
        assert entry.read_text()==source
        receipt=provenance(dest,dest/"entry.dist"/"entry",sha,label,{"__main__"})
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        assert list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print("OneFile",label,json.dumps(receipt,sort_keys=True),flush=True)
        moved=root/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src)
        assert not src.exists() and list(moved.iterdir())==[binary] and digest(binary)==receipt["launcher_sha256"]
        assert binary.read_bytes()[:6]==bytes((127,69,76,70,2,1))
        scratch=root/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=report(run([binary],ambient,clean),label+"-moved-OneFile")
        require_expected(native)
        def semantic_result(p):
            if (p.returncode,p.stdout)!=(native.returncode,native.stdout): return False
            if native.returncode==0: return p.stderr==native.stderr==b""
            return p.stderr.splitlines()[-1:]==native.stderr.splitlines()[-1:]
        audit(binary,root,ambient,clean,semantic_result,label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        print("DIFFERENTIAL",label,
              "JIT_EQ_CP39",(jit.returncode,jit.stdout,jit.stderr)==(0,refs[0].stdout,b""),
              "JIT_EQ_CP312",(jit.returncode,jit.stdout,jit.stderr)==(0,refs[1].stdout,b""),
              "AOT_EQ_CP39",(native.returncode,native.stdout,native.stderr)==(0,refs[0].stdout,b""),
              "AOT_EQ_CP312",(native.returncode,native.stdout,native.stderr)==(0,refs[1].stdout,b""),
              "AOT_EQ_JIT",semantic_result(jit),flush=True)
if __name__=="__main__":
    cli,cp39,sha,label=sys.argv[1:]
    verify(label,str(Path(cli).resolve()),cp39,sha)
