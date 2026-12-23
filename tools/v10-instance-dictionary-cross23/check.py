"""Read-only native direct globals publication boundary diagnostic."""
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
    if not data or b"transferring control:" not in data:
        raise AssertionError("missing host loader receipts")
    for token in (b"libpython", b"ryupy.cpython", b"libcoreclr", b"libhostfxr"):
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
        receipt = provenance(dest, dest / "entry.dist" / "entry", runtime_sha, label, {"__main__"} | {Path(n).stem for n in (files or {})})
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
    chosen={};guards=set();callable_guards=set()
    for name, rec in rows.items():
        if name in chosen:
            assert rec["environment_reason"]==chosen[name] and rec["getter"] is None and rec["setter"] is None and rec["exports"]==[], (name,rec)
        else:
            assert rec["environment_reason"] not in {"explicit-instance","ordinary-direct-globals","ordinary-published-before-failure","ordinary-retained-during-failing-cycle"} and isinstance(rec["getter"],dict) and isinstance(rec["setter"],dict), (name,rec)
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
        assert (name=="RegisterRetryAwareSourceLocated")==(mod in guards), (mod,name,guards)
        assert (name=="RegisterCallableRetrySourceLocated")==(mod in callable_guards), (mod,name,callable_guards)
        assert legacy == (mod not in chosen), (label,mod,legacy,chosen)
        assert rows[mod]["init"]["name"]==targets[0][1],(mod,rows[mod],targets[0])
        regs[mod]={"register":name,"target":targets[0],"all_delegates":targets}
    assert set(regs)==set(rows),regs

    if label=="cold_typed":
        bodies=[m for m in methods.values() if "hot_counter" in m["method"]["name"] and m["body"] is not None]
        typed=[m for m in bodies if m["method"]["signature_hex"]=="00010a0a"]
        assert typed and regs["typed"]["register"]=="RegisterSourceLocated", [(m["method"]["name"],m["method"]["signature_hex"]) for m in bodies]
        print("TYPED_STATIC_REAL_BODY",[(m["token"],m["method"]["name"],m["method"]["signature_hex"]) for m in typed],flush=True)
    # 每个冷终结调用都要消费当次真实 MakeClass 结果，而不是只数程序集里的 MemberRef。
    expected={
        "plain":{"Record":True},"slot":{"Slots":False},"type":{},
        "vars_only":{"Record":True},"indirect":{"Record":True,"Hot":False},
        "inheritance":{"Parent":False,"Child":True},"descriptor":{"Record":True},
        "vars_bounds":{"Slots":False},"typed_control":{"Cold":True,"Hot":False},
    }[label]
    def loc(ins,store=False):
        op=int(ins["opcode"],16)
        if store and 0x0a<=op<=0x0d:return op-0x0a
        if not store and 0x06<=op<=0x09:return op-0x06
        if op in ({0x13,0xfe0e} if store else {0x11,0xfe0c}):return int.from_bytes(bytes.fromhex(ins["operand_hex"]),"little")
        return None
    seen={}
    for method in methods.values():
        if method["body"] is None:continue
        ixs=method["body"]["instructions"];created={}
        for i,ins in enumerate(ixs):
            target=ins.get("target",{})
            if ins["opcode"]=="0x28" and target.get("owner")=="RyuPy.Runtime.PyOps" and target.get("name")=="MakeClass":
                assert i+1<len(ixs)
                destination=loc(ixs[i+1],store=True);assert destination is not None,(label,ixs[i:i+4])
                name=next(x["string"] for x in reversed(ixs[:i]) if x["opcode"]=="0x72")
                assert destination not in created
                created[destination]=(name,i)
            if ins["opcode"]=="0x28" and target.get("owner")=="RyuPy.Runtime.PyOps" and target.get("name") in {"FinalizeOrdinaryClass","FinalizeReflectedOrdinaryClass"}:
                destination=loc(ixs[i-1]);assert destination in created,(label,destination,created,ixs[i-4:i+1])
                name,init=created[destination];assert name not in seen
                assert not any(loc(x,store=True)==destination for x in ixs[init+2:i])
                seen[name]=target["name"]=="FinalizeReflectedOrdinaryClass"
    assert seen==expected,(label,seen,expected)
    if label=="typed_control":
        found=[m for m in methods.values() if m["method"]["name"].endswith("_bump") and m["body"] is not None]
        assert any(m["method"]["signature_hex"]=="00010a0a" for m in found) and regs["numeric"]["register"]=="RegisterSourceLocated"
    print("ACTUAL_INSTANCE_CLASS_LAYOUT",label,seen,flush=True)
    print("ACTUAL_REGISTRATIONS", label, regs, flush=True)




if __name__=="__main__":
    cli,cp39,sha=sys.argv[1:]
    root=Path(__file__).resolve().parents[2]/"tests/fixtures/native_instance_dictionary"
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    refs={
        "plain":b"dicts True True ['a', 'b'] ['b', 'a']\ncached 100 True\nlive 5 changed\nfallback 100 True\nattribute 6\ndeleted ['a']\nrebound True True 8 4\ncleared True 0 8\n",
        "slot":b"no-dict\nno-rebind\n",
        "type":b"existing True {'a': 7}\nlive 9\n",
        "vars_only":b"vars True {'alpha': 5}\nlive 7\nback 11\nno-dict vars() argument must have __dict__ attribute\narity vars expected at most 1 argument, got 2\nkeywords vars() takes no keyword arguments\n",
        "indirect":b"indirect True 7 8\n",
        "inheritance":b"separate 7 9 {'n': 9}\ninherited 7 12 True\n",
        "descriptor":b"property 4 99\nreadonly 4 99\nnodelete 4 99\nupdated 7\n",
        "vars_bounds":b"slot vars() argument must have __dict__ attribute\nframe 7\nclass ()\n",
        "typed_control":b"typed 42 4 9\n",
    }
    rejected={"vars_bounds":b"slot vars() argument must have __dict__ attribute\nframe-refused\nclass-refused\n"}
    for label in ("plain","descriptor","typed_control","inheritance"):
        ref=refs[label]
        place=root/label;entry=place/"entry.py";wanted=rejected.get(label,ref)
        for py in (sys.executable,cp39):output([py,"-BS",entry],place,env,ref,label+" CP")
        output([cli,"--native","run",entry],place,env,wanted,label+" JIT")
        check(label,Path(cli),wanted,sha,{p.name:p.read_bytes() for p in place.glob("*.py") if p!=entry},entry.read_text(),cp39,verify_jit=False)
    print("V10_INSTANCE_DICTIONARY_CROSS_ACCEPTED",flush=True)
