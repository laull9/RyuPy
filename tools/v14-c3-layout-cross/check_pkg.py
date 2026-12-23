"""固定产品的 C3/实例恢复互操作，区分认证与未获签发的真实函数。"""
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
        cmd=[cli,"--native","build",entry,"--onefile","-o",dest]
        if label=="package_future":
            resources=src/"resources.json"
            resources.write_text(json.dumps({"schema_version":1,"modules":[{"module":"door","files":[]}]}),encoding="utf8")
            cmd+=["--resources",resources]
            print("EXPLICIT_OLD_RESOURCE",resources.read_text(),flush=True)
        subprocess.run(cmd,cwd=src,env=env,check=True,timeout=900)
        if entry.read_bytes() != source.encode():
            raise AssertionError("source changed")
        if files is not None and any((pkg / p).read_bytes() != b for p, b in files.items()):
            raise AssertionError("package source changed")
        names={"__main__"}|{n.removesuffix(".py").removesuffix("/__init__").replace("/",".") for n in files}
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
        if mod=="door":
            assert name=="RegisterSourceLocated" and [x.get("string") for x in ixs[start:start+3]]==["door","door","__init__.py"]
            assert (ixs[start+3]["opcode"],ixs[start+3]["operand_hex"],ixs[start+4]["string"])==("0x21","0200000000000000","_internal/resources/v1/modules/door/__init__.py") and [x["opcode"] for x in ixs[start+5:start+7]]==["0x17","0x17"]
        assert rows[mod]["init"]["name"]==targets[0][1],(mod,rows[mod],targets[0])
        regs[mod]={"register":name,"target":targets[0],"all_delegates":targets}
    assert set(regs)==set(rows),regs

    assert regs["producer"]["register"]=="RegisterInstanceSourceLocated" and rows["producer"]["environment_reason"]=="ordinary-reflected-namespace"
    captures=[];edges=[];functions=[]
    for module,rec in regs.items():
        ops=methods[rec["target"][0]]["body"]["instructions"]
        for idx,op in enumerate(ops):
            t=op.get("target",{})
            if t.get("name")=="PrepareSiblingClass" and t.get("owner")=="RyuPy.Runtime.PyOps":
                assert ops[idx-1]["opcode"]=="0x72";edge=ops[idx-1]["string"];assert edge.startswith("@linked:@live:"+module+"#");edges.append(edge)
            if t.get("name")=="ReadLinkedPackageMember" and t.get("owner")=="RyuPy.Runtime.PyModules":
                assert op["opcode"]=="0x28" and t["signature_hex"]=="00021c0e0e" and [x["string"] for x in ops[idx-2:idx]]==["door","Public"]
                save,load,store=ops[idx+1:idx+4];assert {"0xa":"0x6","0xb":"0x7","0xc":"0x8","0xd":"0x9","0x13":"0x11","0xfe0e":"0xfe0c"}[save["opcode"]]==load["opcode"] and save["operand_hex"]==load["operand_hex"]
                assert store["opcode"]=="0x80" and store["field"]["flags"]&0x10 and re.fullmatch(r"m\d+___mv\d+_Saved",store["field"]["name"]);captures.append((module,store["field"]["name"]))
            if t.get("owner")=="RyuPy.Runtime.PyOps" and t.get("name") in ("PublishLinkedFunction","CaptureLinkedFunctionValue"):
                n=t["name"];args=[i.get("string") for i in ops[idx-(3 if n=="CaptureLinkedFunctionValue" else 1):idx]]
                if n=="PublishLinkedFunction":
                    assert module=="producer" and t["signature_hex"]=="0002011c0e"
                    store=ops[idx-3];assert store["opcode"]=="0x28" and store["target"]=={"owner":"RyuPy.Runtime.PyModuleInstances","name":"StoreName","signature_hex":"0003011c0e1c"}
                    assert ops[idx-5]["string"]==args[0] and ops[idx-4]["opcode"] in ("0x6","0x7","0x8","0x9","0x11","0xfe0c")
                    assert (ops[idx-4]["opcode"],ops[idx-4]["operand_hex"])==(ops[idx-2]["opcode"],ops[idx-2]["operand_hex"])
                functions.append([module,n,*args])
    assert sorted(functions)==sorted([["producer","PublishLinkedFunction","read"],["typesrc","CaptureLinkedFunctionValue","read","producer","read"]]),functions
    assert len(captures)==1 and captures[0][0]=="reader",captures
    all_calls=[op for owner in methods.values() for op in (owner.get("body") or {}).get("instructions",[]) if op.get("target",{}).get("name")=="ReadLinkedPackageMember" and op["target"]["owner"]=="RyuPy.Runtime.PyModules"]
    assert len(all_calls)==1
    expected=["@linked:@live:typesrc#Root","@linked:@live:typesrc#Peer","@linked:@live:join#Both,typesrc#Root,typesrc#Peer"]
    if label=="disjoint":expected+=["@linked:@live:n1#Other","@linked:@live:n2#Other","@linked:@live:qjoin#Q,n1#Other,n2#Other"]
    assert sorted(edges)==sorted(expected),(edges,expected)
    if label=="package_future":
        body=methods[regs["typesrc"]["target"][0]]["body"]["instructions"]
        assert {"Ghost","Missing"}.issubset(op["string"] for op in body if op["opcode"]=="0x72")
        assert sum(op.get("target",{}).get("name")=="FunctionMetadata" for op in body)==1
    if label=="disjoint":
        body=methods[regs["qjoin"]["target"][0]]["body"]["instructions"]
        qcalls=[(body[i-2]["string"],body[i-1]["string"]) for i,op in enumerate(body) if op.get("target",{})=={"owner":"RyuPy.Runtime.PyModules","name":"CaptureLinkedQualifiedBase","signature_hex":"00031c1c0e0e"}]
        assert qcalls==[("n1","Other"),("n2","Other")],qcalls
    reflected_classes=[]
    for m,r in regs.items():
        ops=methods[r["target"][0]]["body"]["instructions"]
        for op in ops:
            if op.get("target",{}).get("name")=="FinalizeReflectedOrdinaryClass" and op["target"]["owner"]=="RyuPy.Runtime.PyOps":
                assert op["opcode"]=="0x28" and op["target"]["signature_hex"]=="0001011c"
                reflected_classes.append(m)
    if label=="dict": assert reflected_classes==["__main__"],reflected_classes
    if label=="linked_dict": assert reflected_classes==[],reflected_classes
    if label=="package_future": assert reflected_classes==["typesrc"],reflected_classes
    if label=="package_future":
        native_calls=[op["target"]["name"] for op in methods[regs["typesrc"]["target"][0]]["body"]["instructions"] if op.get("target",{}).get("owner")=="RyuPy.Runtime.PyRuntimeBases"]
        assert "ValidatePreparedSingleBase" in native_calls,native_calls
        print("ACTUAL_NATIVE_DECLARATION_SAME_OWNER",native_calls,flush=True)
    print("ACTUAL_PACKAGE_AND_FUNCTION",label,regs["door"],regs["door.Public"],regs["producer"],captures,functions,edges,reflected_classes,flush=True)

def fail_with(prefix,line):
    return lambda p:p.returncode==1 and p.stdout==prefix and p.stderr.splitlines()[-1:]==[b"NotImplementedError: "+line]

if __name__=="__main__":
    cli,cp39,runtime,case=sys.argv[1:];arm=os.environ["C3_ARM"]
    assert case in {"live","latent","frozen","other","manual","relative","dict","linked_dict","notes","mixed","package_future","mixed_future","disjoint"}
    files={"producer.py":"phase=7\ndef read(self): return phase\n",
        "typesrc.py":"from producer import read\nprint('typesrc entered')\nclass Root:\n    field=read\nclass Peer: pass\n",
        "door/core.py":"from typesrc import Root as Published\n",
        "door/__init__.py":"from door.core import Published as Public\n",
        "door/Public.py":"print('competing child executed')\nvalue=9\n",
        "reader.py":"from door import Public as Saved\n",
        "relay.py":"from reader import Saved as Base\n",
        "join.py":"from relay import Base\nfrom typesrc import Peer\nclass Both(Base,Peer): pass\n"}
    head="from producer import read as callback\nimport producer\n"
    if case=="latent":head+="enabled=False\nif enabled: print(callback.__globals__)\nprint('inactive')\n"
    else:head+="ns=callback.__globals__\nns['phase']=19\nprint('reflect',callback(None))\n"
    if case=="frozen":head+="from reader import Saved\nimport door\ndoor.Public=None\nprint('frozen',Saved is not None)\n"
    if case=="other":
        files["another.py"]="phase=37\ndef read(self): return phase\n"
        head+="import another\nanother.read.__module__='producer'\nns['read']=another.read\n"
    if case=="manual":
        head+="producer.__spec__.loader.exec_module(producer)\nprint('manual',callback is not producer.read)\n"
    if case=="relative":files["door/__init__.py"]="from .core import Published as Public\n"
    if case in {"mixed","mixed_future"}:files["join.py"]="from relay import Base\nimport typesrc as bank\nclass Both(Base,bank.Peer): pass\n"
    source=head+"from join import Both\nfrom typesrc import Root,Peer\nprint('class',Both.__bases__==(Root,Peer),Both.field is callback,Both().field())\n"
    if case=="dict":
        source+="class Cold: pass\nc=Cold()\ntry:\n    m=vars(c)\n    m['x']=9\n    print('dict',m is c.__dict__,c.x)\nexcept (NotImplementedError,AttributeError,NameError): print('dict unavailable')\n"
    if case in {"package_future","mixed_future"}:
        files["typesrc.py"]="from __future__ import annotations\n"+files["typesrc.py"].replace("    field=read\n","    field=read\n    def typed(self,x: Ghost) -> Missing: return x\n")
        source+="print('ann',Both.typed.__annotations__,Both().typed('actual'))\n"
        if case=="package_future":
            files["typesrc.py"]=files["typesrc.py"].replace("    field=read\n","    field=read\n    def dictionary(self): return self.__dict__\n")
            files["typesrc.py"]+="import io\nclass Journal(io.TextIOWrapper):\n    label=\"journal\"\n    def marker(self): return self.label\nclass Revision(Journal): pass\n"
            source+="from typesrc import Journal,Revision\nimport io\nprint(\"declaration\",Journal.__base__ is io.TextIOWrapper,Revision.__base__ is Journal,Revision.__mro__[2:]==io.TextIOWrapper.__mro__,Revision.marker is Journal.marker)\nx=Both()\ntry:\n    m=x.dictionary()\n    m[\"x\"]=9\n    print(\"linked dict\",x.x)\n    print(\"dict owner\",m is x.__dict__,m is vars(x),Both().dictionary(),m is not Both().dictionary())\nexcept (NotImplementedError,AttributeError):\n    print(\"dict unavailable\")\ntry:\n    class Bad(io.BytesIO): pass\n    print(\"other declared\")\nexcept NotImplementedError:\n    print(\"other refused\")\ntry:\n    class Layout(Revision):\n        __dict__={}\n    print(\"layout declared\")\nexcept NotImplementedError:\n    print(\"layout refused\")\n"
            source+="bound=x.field\nf=callback\nf.__dict__[\"__class__\"]=\"package-mask\"\nf.__self__=\"package-fake\"\nprint(\"package bound\",bound.__self__ is x,bound.__func__ is f,bound.__class__ is type(bound),f.__class__ is type(f),bound.__dict__ is f.__dict__,bound(),f.__self__)\n"
    if case=="disjoint":
        files["n1.py"]="class Other:\n    def pick(self): return 31\n"
        files["n2.py"]="class Other:\n    def pick(self): return 47\n"
        files["qjoin.py"]="import n1,n2\nclass Q(n1.Other,n2.Other): pass\n"
        source+="from qjoin import Q\nimport n1,n2\nprint('other',Q.__bases__==(n1.Other,n2.Other),Q().pick())\n"
    if case=="notes":
        source+="e=ValueError('x')\ntry:\n    m=e.add_note\n    m('a')\n    first=e.__notes__\n    BaseException.add_note(e,'b')\n    print('notes',e.__notes__ is first,first,m.__self__ is e)\nexcept (AttributeError,NotImplementedError): print('notes unavailable')\n"
    if case=="linked_dict":
        files["typesrc.py"]=files["typesrc.py"].replace("    field=read\n","    field=read\n    def dictionary(self): return self.__dict__\n")
        source+="x=Both()\ntry:\n    m=x.dictionary()\n    m['x']=9\n    print('linked dict',x.x)\nexcept (NotImplementedError,AttributeError): print('dict unavailable')\n"
    files={n:s.encode() for n,s in files.items()}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);ent=root/"entry.py";ent.write_text(source)
        for n,s in files.items():p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(s)
        results=[]
        for cp in (cp39,sys.executable):
            p=run([cp,"-IBS","-c","import sys;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],os.environ,root);results.append((p.returncode,p.stdout,p.stderr))
        cp=results[1]
        assert all(p[0]==0 and p[1] and p[2]==b"" for p in results),results
        if case=="notes":assert results[0][1].endswith(b"notes unavailable\n") and cp[1].endswith(b"notes True ['a', 'b'] True\n") and results[0][1].split(b"notes unavailable")[0]==cp[1].split(b"notes True")[0]
        else: assert results[0]==cp,results
        print("CP39/CP312",case,results,flush=True)
        expect=cp[1]
        jit=expect
        if arm=="v91" and case=="dict":
            q=subprocess.run([cli,"--native","run",ent],cwd=root,capture_output=True,timeout=300)
            assert q.returncode==1 and q.stdout==b"" and b"E0100" in q.stderr and "内建名称 `vars` 尚未实现".encode() in q.stderr,(q.returncode,q.stdout,q.stderr)
            print("OLD_JIT_STATIC_VARS",case,flush=True);sys.exit(0)
        if arm=="v91" and case=="notes":jit=results[0][1]
        if arm=="v91" and case=="linked_dict":jit=expect.replace(b"linked dict 9\n",b"dict unavailable\n")
        if case=="package_future":
            assert jit.endswith(b"declaration True True True True\nlinked dict 9\ndict owner True True {} True\nother declared\nlayout declared\npackage bound True True True True True 19 package-fake\n"),jit
            jit=jit.replace(b"other declared\nlayout declared\n",b"other refused\nlayout refused\n")
        output([cli,"--native","run",ent],root,os.environ,jit,case+"-"+arm+"-JIT")
        if arm=="v91" or case in {"relative","mixed","mixed_future"}:
            out=root/"out";cmd=[cli,"--native","build",ent,"--onefile","-o",out]
            if case=="mixed_future":
                manifest=root/"resources.json";manifest.write_text(json.dumps({"schema_version":1,"modules":[{"module":"door","files":[]}]}));cmd+=["--resources",manifest]
            q=subprocess.run(cmd,cwd=root,capture_output=True,timeout=300)
            assert q.returncode==1 and b"E0100" in q.stderr and "多继承C3".encode() in q.stderr and not list(out.rglob("*.dll")) and not list(out.rglob("*.rsp")),(case,q.returncode,q.stderr[-1000:]);print("STATIC_REFUSAL",arm,case,flush=True);sys.exit(0)
    accepted=fail_with(b"reflect 19\n"+(b"manual True\n" if case=="manual" else b"")+b"typesrc entered\n",b"linked class source binding requires a plain native value in the current class body") if case in {"other","manual"} else expect
    if case=="linked_dict":accepted=expect.replace(b"linked dict 9\n",b"dict unavailable\n")
    if case=="package_future":
        accepted=expect.replace(b"other declared\nlayout declared\n",b"other refused\nlayout refused\n")
    check(case,Path(cli),accepted,runtime,files,source,cp39,verify_jit=False)
