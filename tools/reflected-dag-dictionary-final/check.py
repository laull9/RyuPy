"""固定产品的 C3/实例恢复互操作，区分认证与未获签发的真实函数。"""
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


def check(label, cli, expected, runtime_sha, files, source, cp39, verify_jit=True, cwd_files=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root = Path(temp)
        src = root / "original"
        src.mkdir()
        entry = src / "entry.py"
        entry.write_text(source, encoding="utf8")
        if files is not None:
            pkg = src
            for name, body in files.items():
                (pkg / name).parent.mkdir(exist_ok=True, parents=True)
                (pkg / name).write_bytes(body)
        print(label, "source", digest(entry), "cli", digest(cli), flush=True)
        if verify_jit and not callable(expected):
            for interpret in (sys.executable, cp39):
                output([interpret, "-BS", entry], src, env, expected, label + "-" + interpret)
            output([cli, "--native", "run", entry], src, env, expected, label + "-JIT")
        dest = src / "out"
        subprocess.run([cli, "--native", "build", entry, "--onefile", "-o", dest],
                       cwd=src, env=env, check=True, timeout=900)
        if entry.read_bytes() != source.encode():
            raise AssertionError("source changed")
        if files is not None and any((pkg / p).read_bytes() != b for p, b in files.items()):
            raise AssertionError("package source changed")
        names={"__main__"} | {Path(n).stem for n in (files or {})}
        if label in {"direct_globals","reexecuted","alias_during_reexec","custom_builtins"}: names.remove("state") # physically present but not imported; must be absent from emitted registry
        receipt = provenance(dest, dest / "entry.dist" / "entry", runtime_sha, label, names)
        dist = dest / "entry.dist"
        manifest = json.loads((dist / "ryupy-artifact.json").read_bytes())
        if (manifest["kind"], manifest["target"]["rid"]) != ("ryupy-native-aot-artifact", "linux-x64"):
            raise AssertionError("wrong inner publication")
        bundle = dest / "entry.onefile"
        if bundle.is_symlink() or list(bundle.iterdir()) != [bundle / "entry"]:
            raise AssertionError("not a standalone OneFile directory")
        receipt.update(verify_payload(dist, bundle / "entry", src / "replay", env))
        print(label, "OneFile provenance", json.dumps(receipt, sort_keys=True), flush=True)
        moved = root / "新 位置"
        moved.mkdir()
        binary = (bundle / "entry").rename(moved / "entry")
        shutil.rmtree(src)
        if src.exists() or list(moved.iterdir()) != [binary] or digest(binary) != receipt["launcher_sha256"]:
            raise AssertionError("OneFile relocation failed")
        header = binary.read_bytes()[:20]
        if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
            raise AssertionError("not a Linux x64 ELF")
        print(label, "ELF", digest(binary), flush=True)
        cwd = root / "empty"
        cwd.mkdir()
        if cwd_files is not None:
            for name, data in cwd_files.items():
                (cwd / name).write_bytes(data)
        scratch = root / "extract"
        scratch.mkdir()
        clean = dict(PATH="", HOME=str(cwd), TMPDIR=str(scratch), PYTHONHOME="/invalid",
                     PYTHONPATH="/invalid", DOTNET_ROOT="/invalid", LC_ALL="C.UTF-8")
        output([binary], cwd, clean, expected, label + "-OneFile")
        audit(binary, root, cwd, clean, expected, label)
        if cwd_files is not None and any((cwd / n).read_bytes() != b for n, b in cwd_files.items()):
            raise AssertionError("runtime modified the reader fixture")
        if any(scratch.iterdir()) or list(moved.iterdir()) != [binary]:
            raise AssertionError("unexpected residue after OneFile exit")


def run(cmd, env, cwd):
    return subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
                          env=env, timeout=120)




def verify_register(pe, manifest_file, label, names):
    BASE=Path(__file__).resolve().parents[2]
    CP312=sys.executable
    data=json.loads(manifest_file.read_bytes())
    rows={m["name"]:m for m in data["modules"]}
    assert len(rows)==len(data["modules"]) and set(rows)==names
    assert set(x["module_name"] for x in data["sources"])==names
    for mod,row in rows.items(): assert row["environment_reason"] and row.get("init"), (mod,row)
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
        if legacy:
            assert rows[mod]["getter"]["name"]==targets[1][1] and rows[mod]["setter"]["name"]==targets[2][1],(mod,rows[mod],targets)
        else:
            assert rows[mod]["getter"] is rows[mod]["setter"] is None and rows[mod]["exports"]==[],(mod,rows[mod])
        assert rows[mod]["init"]["name"]==targets[0][1],(mod,rows[mod],targets[0])
        regs[mod]={"register":name,"target":targets[0],"all_delegates":targets}
    assert set(regs)==set(rows),regs

    layouts=[]; edges=[]
    for mod,rec in regs.items():
        ops=methods[rec["target"][0]]["body"]["instructions"]
        for i,op in enumerate(ops):
            target=op.get("target",{})
            if target.get("owner")=="RyuPy.Runtime.PyOps" and target.get("name")=="PrepareSiblingClass":
                assert op["opcode"]=="0x28" and ops[i-1]["opcode"]=="0x72"
                edges.append(ops[i-1]["string"])
            if target.get("owner")=="RyuPy.Runtime.PyOps" and target.get("name")=="FinalizeReflectedOrdinaryClass":
                assert op["opcode"]=="0x28" and target["signature_hex"]=="0001011c"
                layouts.append(mod)
    if label in {"independent","mixed_plain","parent_pollution"}:
        expected=["left#Twin","right#Twin","join#Pair,left#Twin,right#Twin","join#Child,join#Pair"]
        materialized=["left","right"] if label=="independent" else ["left"]
    elif label=="duplicate":
        expected=["root#Origin","left#Twin,root#Origin","join#Pair,left#Twin,left#Twin","join#Child,join#Pair"]
        materialized=["root"]
    else:
        expected=["root#Origin","left#Twin,root#Origin","right#Twin,root#Origin",
            "join#Pair,"+("right#Twin,left#Twin" if label=="rightfirst" else "left#Twin,right#Twin"),"join#Child,join#Pair"]
        if label=="contradict":
            expected.remove("join#Child,join#Pair");expected+=["join#Reverse,right#Twin,left#Twin","join#Child,join#Pair,join#Reverse"]
        materialized=[] if label in {"plain_control","own_child"} else ["root"]
    assert sorted(edges)==sorted("@linked:@live:"+x for x in expected),(label,edges,expected)
    assert sorted(layouts)==sorted(materialized),(label,layouts,materialized)
    print("ACTUAL_REFLECTED_C3_ROOTS",label,layouts,edges,regs,flush=True)

if __name__=="__main__":
    cli,cp39,runtime_sha,case=sys.argv[1:]
    arm=os.environ["C3_ARM"]
    fx=runpy.run_path(str(Path(__file__).resolve().parents[2]/"tests/aot/ordinary_mi/reflected_dag_dictionary_controls.py"))
    payload=fx["graph"]("stale" if case=="stale_runtime" else case)
    if case=="stale_runtime":payload["entry"]=payload["entry"].replace("try: import root","import importlib\ntry: importlib.import_module('root')")
    source=payload.pop("entry");files={name+".py":s.encode() for name,s in payload.items()}
    with tempfile.TemporaryDirectory() as t:
        st=Path(t);ent=st/"entry.py";ent.write_text(source)
        for n,data in files.items():(st/n).write_bytes(data)
        results=[subprocess.run([cp,"-IBS","-c","import sys;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],cwd=st,capture_output=True,timeout=100) for cp in (cp39,sys.executable)]
        expected=results[0].stdout
        assert expected and all(p.returncode==0 and p.stderr==b'' and p.stdout==expected for p in results)
        print("DUAL_CP",case,expected,flush=True)
        def late(p):return p.returncode==1 and p.stdout==expected[:expected.index(b"hook ")] and p.stderr.splitlines()[-1:]==[b"NotImplementedError: reflected instance layout protocol mutation is not supported"]
        def own_child(p):return p.returncode==1 and p.stdout==b"" and p.stderr.splitlines()[-1:]==[b"AttributeError: 'Child' object has no attribute '__dict__'"]
        def stale(p):return p.returncode==1 and p.stdout==b"failed\nfresh True\n" and p.stderr.splitlines()[-1:]==[b"NotImplementedError: linked diamond requires exact committed classes from current compiled module executions"]
        def stale_jit(p):return p.returncode==1 and p.stdout==b"failed\nfresh True\n" and p.stderr.splitlines()[-1:]==[b"AttributeError: 'Child' object has no attribute '__dict__'"]
        if case=="parent_pollution":
            assert expected.endswith(b"write refused\n")
            pollution_prefix=expected.removesuffix(b"write refused\n")
            # CP rejects the type.__dict__ write itself. Native plain legacy historically permits it.
            # Existing JIT remains unprotected; the signed C3 object must refuse each downstream step.
            old_output=pollution_prefix+b"plain changed\nread {}\nsaved method left/right\nfresh method left/right\nconstruct accepted\nwrite accepted\n"
            new_output=pollution_prefix+b"plain changed\nread refused\nsaved method refused\nfresh method refused\nconstruct refused\nwrite refused on child\n"
            def old_pollution(p):return p.returncode==1 and p.stdout==old_output and p.stderr.splitlines()[-1:]==[b"NotImplementedError: class __dict__ deletion is not supported"]
            def new_pollution(p):return p.returncode==1 and p.stdout==new_output and p.stderr.splitlines()[-1:]==[b"NotImplementedError: class __dict__ deletion is not supported"]
        if arm=="e828":
            assert case in {"stale","parent_pollution"}
            output([cli,"--native","run",ent],st,os.environ,stale_jit if case=="stale" else old_pollution,case+"-old-JIT")
            if case=="parent_pollution":sys.exit(0)
        if case=="stale":
            if arm!="e828":output([cli,"--native","run",ent],st,os.environ,stale_jit,case+"-ordinary-JIT")
            out=st/"out";p=subprocess.run([cli,"--native","build",ent,"--onefile","-o",out],cwd=st,capture_output=True,timeout=300)
            assert p.returncode==1 and p.stdout==b"" and b"E0100" in p.stderr and "多继承C3".encode() in p.stderr and not list(out.rglob("*.dll")) and not list(out.rglob("*.rsp")),(arm,case,p.stderr)
            print("SAME_STALE_STATIC_REFUSAL",arm,flush=True);sys.exit(0)
        if case in fx["STATIC"]:
            p=subprocess.run([cli,"--native","run",ent],cwd=st,capture_output=True,timeout=120)
            print("JIT_OLD_LAYOUT_CONTROL",case,p.returncode,p.stdout,p.stderr,flush=True)
            if case=="empty":assert p.returncode==0 and p.stdout==expected and not p.stderr
            else:assert p.returncode==1 and not p.stdout and (b"E0100" in p.stderr or b"nonempty user __slots__ is not supported" in p.stderr)
            out=st/"out";p=subprocess.run([cli,"--native","build",ent,"--onefile","-o",out],cwd=st,capture_output=True,timeout=300)
            assert p.returncode==1 and b"E0100" in p.stderr and "多继承C3".encode() in p.stderr and not list(out.rglob("*.dll")) and not list(out.rglob("*.rsp")),(case,p.stderr)
            print("STATIC_REFUSAL",case,flush=True);sys.exit(0)
        output([cli,"--native","run",ent],st,os.environ,late if case=="late_hook" else own_child if case=="own_child" else stale_jit if case=="stale" else old_pollution if case=="parent_pollution" else expected,case+"-ordinary-JIT")
    check(case,Path(cli),late if case=="late_hook" else own_child if case=="own_child" else stale if case=="stale_runtime" else new_pollution if case=="parent_pollution" else expected,runtime_sha,files,source,cp39,verify_jit=False)
