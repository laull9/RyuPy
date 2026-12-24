"""真实旧/新ABC本地硬源与provider来源诊断；不把provider产物记作纯原生。"""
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
    registers=[x for x in cold["body"]["instructions"] if x.get("target",{}).get("owner")=="RyuPy.Runtime.PyModules" and x.get("target",{}).get("name")=="RegisterSourceLocated"]
    strings={x.get("string") for x in cold["body"]["instructions"] if isinstance(x.get("string"),str)}
    assert len(registers)==len(names) and names<=strings,(registers,strings)
    print("ACTUAL_HARD_REGISTERS",label,len(registers),sorted(names),flush=True)
    calls=[(m["method"]["name"],x.get("target",{})) for m in methods for x in m["body"].get("instructions",[]) if x.get("target",{}).get("owner","").startswith("RyuPy.Runtime.PyModules")]
    print("ACTUAL_MODULE_CALLS", label,calls[:40],flush=True)

def report(p,label):
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return p



def provider_receipt(dest):
    build=(dest/"entry.build").resolve(strict=True)
    attempt,=build.glob("attempt-*")
    project,=attempt.rglob("Host.csproj")
    refs={Path(n.text).name:Path(n.text).resolve(strict=True) for n in ET.parse(project).findall("./ItemGroup/Reference/HintPath")}
    pe=refs["entry.dll"]
    assert set(refs)=={"entry.dll","RyuPy.Runtime.dll","RyuPy.CPython.dll"} and all(p.is_relative_to(attempt) for p in refs.values()),refs
    decoder=Path.cwd()/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    decoded=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],Path.cwd(),os.environ)
    assert decoded.returncode==0,decoded.stderr[-500:]
    d=json.loads(decoded.stdout)
    assert d["sha256"]==digest(pe)
    for m in d["methods"]:
        if m["body"] and m["method"]["name"]=="__init_functions":
            ins=m["body"]["instructions"]
            registers=[x for x in ins if x.get("target",{}).get("owner")=="RyuPy.Runtime.PyModules" and x.get("target",{}).get("name")=="RegisterSourceLocated"]
            assert len(registers)==1 and any(x.get("string")=="__main__" for x in ins) and not any(x.get("string")=="abc" for x in ins)
            print("ACTUAL_PROVIDER_REGISTER",[(x.get("string"),x.get("target")) for x in ins if "string" in x or "target" in x],flush=True)
    rsp,=attempt.rglob("*.ilc.rsp")
    lines=rsp.read_text(encoding="utf-8-sig").splitlines()
    relevant=[line.strip() for line in lines if any(x in line for x in ("RyuPy.CPython.dll","RyuPy.Runtime.dll","entry.dll"))]
    assert all(sum(Path(line.removeprefix("-r:").strip('"')).name==name for line in relevant)==1 for name in refs),relevant
    print("ACTUAL_PROVIDER_ILC",digest(rsp),relevant,flush=True)

def verify(label,cli,cp39,sha):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LANG="C.UTF-8",PYTHONHASHSEED="0")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        root=Path(tmp);src=root/"original";src.mkdir();entry=src/"entry.py";dest=src/"out"
        ambient=root/"ambient";ambient.mkdir()
        hard=label!="provider_owned"
        strict=label=="strict_hard"
        pure=label=="hard_native"
        if hard:
            (src/"abc.py").write_text((Path(__file__).parent/"abc.txt").read_text())
        entry.write_text((Path(__file__).parent/("hard.py" if hard else "owned.py")).read_text())
        refs=[report(run([cp,"-BS",entry],ambient,env),"CP-"+label+"-"+str(cp)) for cp in (cp39,sys.executable)]
        if pure:
            assert all((p.returncode,p.stdout,p.stderr.splitlines()[-1:])==(1,b"",[b"AttributeError: module 'abc' has no attribute 'marker'"]) for p in refs)
            jit=report(run([cli,"--native","run",entry],ambient,env),label+"-native-JIT")
            build=report(run([cli,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=900),label+"-native-BUILD")
            assert (jit.returncode,jit.stdout,jit.stderr)==(0,b"hard 73 True True\n",b"")
            assert build.returncode==0,label
            manifest=json.loads((dest/"entry.dist"/"ryupy-artifact.json").read_bytes())
            names={m["name"] for m in manifest["modules"]}
            assert names=={"__main__","abc"}
            print("ACTUAL_HARD_SOURCE_NAMES",label,sorted(names),flush=True)
            receipt=provenance(dest,dest/"entry.dist"/"entry",sha,label,names)
            dist=dest/"entry.dist";bundle=dest/"entry.onefile"
            assert list(bundle.iterdir())==[bundle/"entry"]
            receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
            print("OneFile",label,json.dumps(receipt,sort_keys=True),flush=True)
            moved=root/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
            shutil.rmtree(src)
            assert not src.exists() and list(moved.iterdir())==[binary] and digest(binary)==receipt["launcher_sha256"]
            scratch=root/"extract";scratch.mkdir()
            clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
            native=report(run([binary],ambient,clean),label+"-moved-OneFile")
            def same(p):return (p.returncode,p.stdout,p.stderr)==(native.returncode,native.stdout,native.stderr)
            assert same(jit) and binary.read_bytes()[:6]==bytes((127,69,76,70,2,1))
            audit(binary,root,ambient,clean,same,label)
            assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
            print("HARD_SOURCE_ACTUAL",label,"AOT_EQ_JIT",same(jit),flush=True)
            return
        # 仅原版stdlib的provider接口；应用和本地硬源必须是CIL，不允许委派后执行。
        sys.path.insert(0,str(Path.cwd()/"tests/cpython"))
        from support import standalone_layout, provider_data, rid, audit_native_paths, inspect_host_report
        subprocess.run(["uv","venv","--python",sys.executable,str(src/".venv")],env=env,check=True,timeout=90)
        flags=[cli,"--cpython-provider","auto"]
        if strict:
            flags+=["--experimental-stock-module-namespaces","--require-cil-import-plan"]
        build=report(run([*flags,"build",entry,"--aot","-o",dest],src,env,timeout=1200),label+"-provider-BUILD")
        if hard:
            assert build.returncode==1 and not build.stdout and b"[E0100]" in build.stderr and b"abc.py" in build.stderr and "拒绝同名遮蔽".encode() in build.stderr
            assert not list(dest.rglob("entry.dll")) and not list(dest.rglob("*.ilc.rsp")) and not list(dest.rglob("entry.onefile/entry"))
            print("STATIC_PROVIDER_CONFLICT",label,"ENTRY_PE_PRESENT False ILC_PRESENT False LAUNCHER_PRESENT False",flush=True)
            return
        assert build.returncode==0,label
        assert all((p.returncode,p.stdout,p.stderr)==(0,b"stock abc ABCMeta ABC True True\n",b"") for p in refs)
        layout=standalone_layout(build.stderr,dest,"entry",rid())
        payload=provider_data(dest,"entry","standalone")
        record=json.loads((payload/"cpython-provider.json").read_text())
        cfg=json.loads((payload/"ryupy-cpython.json").read_text())
        print("ACTUAL_PROVIDER_CONFIG",label,record.get("execution"),record.get("entry_provider"),record.get("delegated_local_modules"),record.get("dynamic_modules"),cfg.get("schema"),cfg.get("modules"),cfg.get("cil_import_policy"),flush=True)
        print("ACTUAL_PROVIDER_SOURCE_PLAN",label,record.get("dependency_collection",{}).get("module_namespaces"),record.get("dependency_collection",{}).get("cil_import_plan"),flush=True)
        assert record.get("execution")=="ryupy_compiled_entry" and record.get("entry_provider")=="ryupy_compiled_source"
        assert record.get("delegated_local_modules")==[] and not cfg.get("entry_script") and "abc" in cfg.get("modules",[])
        provider_receipt(dest)
        moved=root/"已搬迁 provider"
        shutil.move(layout.dist,moved)
        exe=moved/layout.native.name
        shutil.rmtree(src)
        assert not src.exists()
        audit_native_paths(moved)
        host=ambient/"host.json"
        clean=dict(env,PATH="",PYTHONHOME="/missing",PYTHONPATH="/missing",RYUPY_CPYTHON_REPORT=str(host),HOME=str(ambient))
        if strict:clean["RYUPY_CPYTHON_EXECUTION_AUDIT"]="1"
        p=report(run([exe],ambient,clean,timeout=180),label+"-provider-relocated")
        if host.exists():
            observed=json.loads(host.read_text())
            print("ACTUAL_PROVIDER_HOST",label,json.dumps({k:observed.get(k) for k in ("state","python_library","shim_library","module_paths","cil_import_policy","execution_audit")},default=str)[:18000],flush=True)
            if p.returncode==0:inspect_host_report(host,moved)
        elif p.returncode==0:
            raise AssertionError("missing actual provider host report")
        assert (p.returncode,p.stdout,p.stderr)==(refs[1].returncode,refs[1].stdout,refs[1].stderr) and host.exists()
        print("PROVIDER_CP_EQ",label,True,flush=True)
if __name__=="__main__":
    cli,cp39,sha,label=sys.argv[1:]
    verify(label,str(Path(cli).resolve()),cp39,sha)
