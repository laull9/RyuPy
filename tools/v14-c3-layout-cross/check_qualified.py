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

    found=[]
    for mod,rec in regs.items():
        ops=methods[rec["target"][0]]["body"]["instructions"]
        for ix,op in enumerate(ops):
            target=op.get("target",{}); name=target.get("name")
            if target.get("owner")=="RyuPy.Runtime.PyOps" and name in ("CaptureLinkedNamespaceValue","CaptureLinkedFunctionValue","PublishLinkedFunction"):
                assert op["opcode"]=="0x28"
                args=[i.get("string") for i in ops[ix-(3 if name=="CaptureLinkedFunctionValue" else 1):ix]]
                assert all(isinstance(a,str) for a in args)
                if name=="PublishLinkedFunction" and regs[mod]["register"]=="RegisterInstanceSourceLocated":
                    assert op["target"]["signature_hex"]=="0002011c0e" and ix>=6
                    store=ops[ix-3];assert store["opcode"]=="0x28" and store["target"]=={"owner":"RyuPy.Runtime.PyModuleInstances","name":"StoreName","signature_hex":"0003011c0e1c"}
                    assert ops[ix-5]["string"]==args[0] and ops[ix-4]["opcode"] in ("0x6","0x7","0x8","0x9","0x11","0xfe0c")
                    assert (ops[ix-4]["opcode"],ops[ix-4]["operand_hex"])==(ops[ix-2]["opcode"],ops[ix-2]["operand_hex"])
                found.append([mod,name,*args])
    arm=os.environ["C3_ARM"]
    kind=regs["producer"]["register"]
    assert kind=="RegisterInstanceSourceLocated" and rows["producer"]["environment_reason"]=="ordinary-reflected-namespace"
    assert sorted(found)==sorted([["origin","CaptureLinkedFunctionValue","read","producer","read"],["producer","PublishLinkedFunction","read"]]),found
    layouts=[]
    for mod,rec in regs.items():
        for op in methods[rec["target"][0]]["body"]["instructions"]:
            if op.get("target",{}).get("name")=="FinalizeReflectedOrdinaryClass" and op["target"]["owner"]=="RyuPy.Runtime.PyOps":
                layouts.append(mod)
    assert layouts==["origin"],layouts
    qualified=[]
    for mod,rec in regs.items():
        body=methods[rec["target"][0]]["body"]["instructions"]
        for ix,op in enumerate(body):
            rr=op.get("target",{})
            if rr.get("owner")=="RyuPy.Runtime.PyModules" and rr.get("name")=="CaptureLinkedQualifiedBase":
                assert op["opcode"]=="0x28" and rr["signature_hex"]=="00031c1c0e0e"
                fld,save,load,m,n=body[ix-5:ix]
                if fld["opcode"]=="0x28":
                    assert fld["target"]=={"owner":"RyuPy.Runtime.PyErrors","name":"LoadName","signature_hex":"00021c1c0e"}
                    fld,alias=body[ix-7:ix-5];assert alias["opcode"]=="0x72"
                else: alias=None
                assert fld["opcode"]=="0x7e" and fld["field"]["flags"]&0x10
                local=re.fullmatch(r"m\d+___mv\d+_(\w+)",fld["field"]["name"]).group(1)
                if alias:assert alias["string"]==local
                assert {"0xa":"0x6","0xb":"0x7","0xc":"0x8","0xd":"0x9","0x13":"0x11","0xfe0e":"0xfe0c"}[save["opcode"]]==load["opcode"] and save["operand_hex"]==load["operand_hex"]
                qualified.append((mod,local,m["string"],n["string"]))
    assert qualified==[("join","first","a","A"),("join","second","b","B")],qualified
    if label=="qualified_future":
        body=methods[regs["origin"]["target"][0]]["body"]["instructions"]
        assert {"Ghost","Missing"}.issubset(op["string"] for op in body if op["opcode"]=="0x72")
        assert sum(op.get("target",{}).get("name")=="FunctionMetadata" for op in body)==1
    native_calls=[op["target"]["name"] for op in methods[regs["origin"]["target"][0]]["body"]["instructions"] if op.get("target",{}).get("owner")=="RyuPy.Runtime.PyRuntimeBases"]
    assert "ValidatePreparedSingleBase" in native_calls,native_calls
    print("ACTUAL_NATIVE_DECLARATION_SAME_OWNER",native_calls,flush=True)
    print("ACTUAL_QUALIFIED_REFLECTED",label,qualified,flush=True)
    print("ACTUAL_LINKED_ROOT_LAYOUT",arm,layouts,flush=True)
    class_edges=[]
    for mod,rec in regs.items():
        body=methods[rec["target"][0]]["body"]["instructions"]
        if mod=="facade":
            assert check_imports(mod,body,payload[mod])==[("origin","Root","Shared")]
        for ix,op in enumerate(body):
            ref=op.get("target",{})
            if ref.get("owner")=="RyuPy.Runtime.PyOps" and ref.get("name")=="PrepareSiblingClass":
                assert body[ix-1]["opcode"]=="0x72" and op["opcode"]=="0x28"
                key=body[ix-1]["string"];assert key.startswith("@linked:@live:"+mod+"#"),key
                class_edges.append(key.removeprefix("@linked:@live:"))
    assert sorted(class_edges)==sorted(["origin#Root","a#A,origin#Root","b#B,origin#Root","join#Z,a#A,b#B"]),class_edges
    print("REFLECTION_CLASS_RECEIPT",label,arm,rows["producer"]["environment_reason"],regs,found,class_edges,flush=True)

def expected_ops(source):
    return [(st.module,a.name,a.asname or a.name) for st in ast.parse(source).body if isinstance(st,ast.ImportFrom) for a in st.names]
def check_imports(module,body,code):
    observed=[]; fields=set()
    for i,op in enumerate(body):
        rr=op.get("target",{})
        if rr.get("owner")!="RyuPy.Runtime.PyModules" or rr.get("name")!="ImportAttr":continue
        assert rr["signature_hex"]=="00021c0e0e" and op["opcode"]=="0x28" and i>=2
        raw=body[i-2:i];assert all(o["opcode"]=="0x72" for o in raw)
        st,ld,field=body[i+1:i+4];pairs={"0xa":"0x6","0xb":"0x7","0xc":"0x8","0xd":"0x9","0x13":"0x11","0xfe0e":"0xfe0c"}
        assert pairs.get(st["opcode"])==ld["opcode"] and st["operand_hex"]==ld["operand_hex"],(module,raw,[st,ld,field])
        assert field["opcode"]=="0x80" and field["field"]["flags"]&0x10
        m=re.fullmatch(r"m\d+___mv\d+_(\w+)",field["field"]["name"]);assert m is not None
        assert field["field_token"] not in fields; fields.add(field["field_token"])
        observed.append((raw[0]["string"],raw[1]["string"],m.group(1)))
    assert observed==expected_ops(code),(module,observed,expected_ops(code));return observed

if __name__=="__main__":
    cli,cp39,runtime_sha,case=sys.argv[1:];arm=os.environ["C3_ARM"]
    assert case in {"qualified_reflected","qualified_future","native_mixed"}
    payload={"producer":"phase=7\ndef read(self): return phase\n","origin":"from producer import read\nprint('module entered')\nclass Root:\n    field=read\n    def dictionary(self): return self.__dict__\n","a":"from origin import Root as Base\nclass A(Base): pass\n","b":"from origin import Root as Base\nclass B(Base): pass\n","join":"import a as first\nimport b as second\nclass Z(first.A,second.B): pass\n"}
    source="from producer import read as callback\nns=callback.__globals__\nns['phase']=19\nprint('reflected',callback(None))\nfrom join import Z\nprint('class',Z.field is callback,Z().field())\n"
    if case in {"qualified_future","native_mixed"}:
        payload["origin"]="from __future__ import annotations\n"+payload["origin"]+"    def typed(self,x: Ghost) -> Missing: return x\n"
        source+="print('ann',Z.typed.__annotations__,Z().typed('actual'))\n"
        payload["origin"]+="import io\nclass Journal(io.TextIOWrapper):\n    label=\"journal\"\n    def marker(self): return self.label\nclass Revision(Journal): pass\n"
        source+="from origin import Journal,Revision\nimport io\nprint(\"declaration\",Journal.__base__ is io.TextIOWrapper,Revision.__base__ is Journal,Revision.__mro__[2:]==io.TextIOWrapper.__mro__,Revision.marker is Journal.marker)\n"
    if case=="qualified_future": source+="z=Z()\nanother=Z()\nmd=z.dictionary()\nmd[\"x\"]=8\nprint(\"layout\",md is vars(z),md is z.__dict__,z.x,another.dictionary(),md is not another.dictionary())\nz.__dict__={\"new\":9}\nprint(\"replace\",z.dictionary()[\"new\"],md[\"x\"],z.dictionary() is md)\ndel z.__dict__\nprint(\"clear\",z.dictionary(),md[\"x\"])\nm=z.field\nf=callback\nf.__dict__[\"__class__\"]=\"mask\"\nf.__self__=\"pretend\"\nprint(\"bound\",m.__self__ is z,m.__func__ is f,m.__class__ is type(m),f.__class__ is type(f),m.__dict__ is f.__dict__,m(),f.__self__)\n"
    files={name+".py":s.encode() for name,s in payload.items()}
    expected=b"reflected 19\nmodule entered\nclass True 19\n"
    if case in {"qualified_future","native_mixed"}:expected+=b"ann {'x': 'Ghost', 'return': 'Missing'} actual\ndeclaration True True True True\n"
    if case=="qualified_future": expected+=b"layout True True 8 {} True\nreplace 9 8 False\nclear {} 8\nbound True True True True True 19 pretend\n"
    if case=="native_mixed":
        source+="class Mixed(Revision,Z): pass\nprint('mixed',Mixed.__bases__==(Revision,Z))\n"
        expected+=b"mixed True\n"
    with tempfile.TemporaryDirectory() as t:
        st=Path(t);ent=st/"entry.py";ent.write_text(source)
        for n,data in files.items():(st/n).write_bytes(data)
        for cp in (cp39,sys.executable):output([cp,"-IBS","-c","import sys;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],st,os.environ,expected,case+"-CP-"+cp)
        if case=="native_mixed":
            r=run([cli,"--native","run",ent],os.environ,st)
            print("ACTUAL_NATIVE_CROSS_JIT",r.returncode,r.stdout,r.stderr,flush=True)
            assert r.returncode!=0 and ((r.stdout==expected.removesuffix(b"mixed True\n") and b"NotImplementedError" in r.stderr) or (not r.stdout and b"E0100" in r.stderr))
            out=st/"out";r=run([cli,"--native","build",ent,"--onefile","-o",out],os.environ,st)
            print("ACTUAL_NATIVE_CROSS_AOT",r.returncode,r.stdout,r.stderr,flush=True)
            assert r.returncode!=0 and b"E0100" in r.stderr and not list(out.rglob("*.dll")) and not list(out.rglob("*.rsp"))
            sys.exit(0)
        output([cli,"--native","run",ent],st,os.environ,expected,case+"-"+arm+"-JIT")
    def refused(p):return p.returncode==1 and p.stdout==b"reflected 19\nmodule entered\n" and p.stderr.splitlines()[-1:]==[b"NotImplementedError: linked diamond requires exact committed classes from current compiled module executions"]
    check(case,Path(cli),expected,runtime_sha,files,source,cp39,verify_jit=False)
