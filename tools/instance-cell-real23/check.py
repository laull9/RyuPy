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
verify_owned_factory = runpy.run_path(str(Path(__file__).with_name("owned_pe.py")))["verify_owned_factory"]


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


def check(label, cli, expected, runtime_sha, files, source, cp39, verify_jit=True, cwd_files=None, flags_extra=(), allow_static=False):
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
        flags=list(flags_extra)
        if "--instance-module" in flags:
            resource=src/"resources.json"
            resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":"plugin","files":[]}]}))
            flags.extend(["--resources",resource])
        if label=="class_boundary":
            resource=src/"resources.json"
            resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":"subject","files":[]}]}))
            flags=["--instance-module","subject","--resources",resource]
        build=subprocess.run([cli,"--native","build",entry,"--onefile","-o",dest,*flags],
                             cwd=src,env=env,capture_output=True,timeout=900)
        print(label,"BUILD",build.returncode,build.stdout[-4000:],build.stderr[-8000:],flush=True)
        if build.returncode:
            assert allow_static and re.search(rb"E\d{4}",build.stdout+build.stderr), (label,build.returncode)
            if label.startswith("direct_"):assert b"E0100" in build.stdout+build.stderr
            assert not list(dest.rglob("*.dll")) and not (dest/"entry.onefile"/"entry").exists(),label
            print(label,"STATIC_REJECTION_NO_PE",flush=True)
            return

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
    if "typed" in rows:
        assert regs["typed"]["register"]=="RegisterSourceLocated"
        assert any(m["body"] and m["method"]["name"].endswith("_bump") and
                   m["method"]["signature_hex"]=="00010a0a" for m in methods.values())
    if label=="real_retrying":
        # 只证原入口在首阻前的实际模块归属与物理执行，不声称其尚未到达的闭包合同。
        assert set(regs)=={"__main__","retrying"} and regs["retrying"]["register"]=="RegisterSourceLocated"
        print("UPSTREAM_FIRST_BLOCKER_NO_CLOSURE_CLAIM",flush=True)
        return
    if label.startswith("owned_cells_"):
        assert chosen=={"plugin":"ordinary-nested-direct-globals"},(label,chosen)
    if label=="class_boundary":
        assert chosen=={"subject":"explicit-instance"},(label,chosen)
    if label=="legacy_cells":
        assert not chosen,(label,chosen)
    if label in ("plugin_recovery","plugin_reflection","plugin_unreached","plugin_first_success"):
        assert "plugin" not in chosen
    if label=="plugin_top_level":
        assert "plugin" in chosen, (label,rows["plugin"])
    def integer(ins):
        op=int(ins["opcode"],16)
        if op==0x15:return -1
        if 0x16<=op<=0x1e:return op-0x16
        if op in (0x1f,0x20,0x21):return int.from_bytes(bytes.fromhex(ins["operand_hex"]),"little",signed=True)
        raise AssertionError(ins)
    sources=set()
    for method in methods.values():
        if method["body"] is None:continue
        seq=method["body"]["instructions"]
        for i,ins in enumerate(seq):
            r=ins.get("target",{})
            if ins["opcode"]=="0x28" and r.get("owner")=="RyuPy.Runtime.PyTraceback" and r.get("name")=="CreateLegacyCodeSourceV1":
                assert seq[i+1]["opcode"]=="0x80"
                sources.add(seq[i+1]["field_token"])
    initialized=set();defined={};layouts={};owned_layouts={}
    for i,ins in enumerate(ixs):
        r=ins.get("target",{})
        if ins["opcode"]!="0x28":continue
        if r.get("owner")=="RyuPy.Runtime.PySignature" and r.get("name")=="Create":
            assert ixs[i+1]["opcode"]=="0x80";initialized.add(ixs[i+1]["field_token"])
        if r.get("owner")=="RyuPy.Runtime.PyOps" and r.get("name")=="FunctionDefinitionWithSource":
            assert ixs[i-4]["opcode"]=="0x7e" and ixs[i-3]["opcode"]=="0x72"
            assert ixs[i-1]["opcode"]=="0x7e";field=ixs[i-4]["field_token"]
            assert field in initialized
            defined[field]=(ixs[i-3]["string"],ixs[i-1]["field_token"])
        if r.get("owner")=="RyuPy.Runtime.PyOps" and r.get("name")=="FunctionOwnedClosureLayout":
            start=next(j for j in range(i-1,-1,-1) if ixs[j]["opcode"]=="0x7e")
            source=ixs[start]["field_token"]
            assert ixs[start-1]["opcode"]=="0x7e"
            field=ixs[start-1]["field_token"]
            assert field in defined and defined[field][1]==source
            count=integer(ixs[start+1]);assert count>=0 and ixs[start+2]["opcode"]=="0x8d"
            names=[]
            for k in range(count):
                dup,num,txt,store=ixs[start+3+4*k:start+7+4*k]
                assert dup["opcode"]=="0x25" and integer(num)==k and txt["opcode"]=="0x72" and store["opcode"] in ("0xa4","0xa2")
                names.append(txt["string"])
            assert start+3+4*count==i and field not in owned_layouts
            owned_layouts[field]=names
        if r.get("owner")=="RyuPy.Runtime.PyOps" and r.get("name")=="FunctionClosureLayout":
            start=next(j for j in range(i-1,-1,-1) if ixs[j]["opcode"]=="0x7e")
            field=ixs[start]["field_token"]
            assert field in defined and defined[field][1] in sources
            count=integer(ixs[start+1]);assert count>0 and ixs[start+2]["opcode"]=="0x8d"
            names=[]
            for k in range(count):
                dup,num,txt,store=ixs[start+3+4*k:start+7+4*k]
                assert dup["opcode"]=="0x25" and integer(num)==k and txt["opcode"]=="0x72" and store["opcode"] in ("0xa4","0xa2")
                names.append(txt["string"])
            assert start+3+4*count==i and field not in layouts
            layouts[field]=names
    actual={defined[field][0]:names for field,names in layouts.items()}
    assert len(actual)==len(layouts),(label,actual)
    if label.startswith("owned_cells_"):
        assert not actual,(label,actual)
        new_actual={defined[field][0]:names for field,names in owned_layouts.items()}
        assert len(new_actual)==len(owned_layouts)
        assert new_actual=={"root_value":[],"install":[],"install.<locals>.dispatch":["state","prefix"],"install.<locals>.peek":["prefix","state"],"install.<locals>.no_capture":[]},(label,new_actual)
        print("ACTUAL_OWNED_PUBLIC_LAYOUTS",label,new_actual,flush=True)
        verify_owned_factory(label,methods,ixs,defined,integer)
    else:
        assert not owned_layouts,(label,owned_layouts)
    if label=="legacy_cells":
        assert actual=={"install.<locals>.dispatch":["state","prefix"],"install.<locals>.peek":["prefix","state"]},actual
    if label=="class_boundary":
        assert not actual,actual

    if label in ("plugin_recovery","plugin_reflection","plugin_unreached","plugin_first_success"):
        assert actual.get("register.<locals>.dispatch")==["state","prefix"],(label,actual)
    print("ACTUAL_CLOSURE_LAYOUTS",label,actual,flush=True)
    for field,names in layouts.items():
        makers=[]
        for method in methods.values():
            if method["body"] is None:continue
            seq=method["body"]["instructions"]
            for i,ins in enumerate(seq):
                if ins["opcode"]!="0x7e" or ins.get("field_token")!=field:continue
                if i+3>=len(seq):continue
                if not (seq[i+1]["opcode"]=="0x14" and seq[i+2]["opcode"]=="0xfe06" and
                    seq[i+3]["opcode"]=="0x73" and seq[i+3]["target"]["owner"]=="RyuPy.Runtime.PyCall"):continue
                end=next(j for j in range(i+4,len(seq)) if seq[j]["opcode"]=="0x73" and seq[j].get("target",{}).get("owner")=="RyuPy.Runtime.PyFunction")
                assert seq[end]["target"]["name"]==".ctor"
                arrays=[j for j in range(i+4,end) if seq[j]["opcode"]=="0x8d"]
                assert arrays and integer(seq[arrays[-1]-1])==len(names),(label,field,names,seq[i:end+1])
                makers.append((method["token"],seq[i+2]["token"]))
        assert makers,(label,field,names)
        print("ACTUAL_CAPTURE_SIGNATURE",label,defined[field],names,makers,flush=True)
        if label in ("plugin_recovery","plugin_reflection","plugin_unreached","plugin_first_success") and defined[field][0]=="register.<locals>.dispatch":
            # 由同一签名字段的真实构造委托跳转到实际core，不按方法名推断。
            core_tokens={ins["token"] for _,thunk in makers for ins in methods[thunk]["body"]["instructions"]
                         if ins["opcode"]=="0x28" and ins.get("token") in methods}
            reads=[]
            for token in core_tokens:
                seq=methods[token]["body"]["instructions"]
                for at,ins in enumerate(seq):
                    target=ins.get("target",{})
                    if (ins["opcode"],target.get("owner"),target.get("name"))!=("0x28","RyuPy.Runtime.PyOps","CellGetFree"):
                        continue
                    assert seq[at-1]["opcode"]=="0x72"
                    offset=at-2
                    if seq[offset]["opcode"]=="0x6a":offset-=1
                    index=integer(seq[offset])
                    name=seq[at-1]["string"]
                    assert 0<=index<len(names) and names[index]==name
                    assert seq[offset-1]["opcode"] in ("0x2","0x3","0x4","0x5","0x6","0x7","0x8","0x9","0xe","0x11","0xfe09","0xfe0c"),seq[offset-1]
                    reads.append((token,index,name))
            assert {(i,n) for _,i,n in reads}=={(0,"state"),(1,"prefix")},reads
            print("EXACT_ENV_READ_BINDINGS",label,reads,flush=True)

    print("ACTUAL_REGISTRATIONS", label, regs, flush=True)






FACTORY="""def root_value(): return version
def install(prefix):
    state={"count":0}
    def dispatch(event):
        state["count"]=state["count"]+1
        return version,prefix,event,state["count"]
    def peek():
        return prefix,state["count"],version
    def no_capture():
        return version
    return dispatch,peek,no_capture
"""
PROBE="""def read_cells(fn,peer,other,zero,root):
    try:
        cells=fn.__closure__
    except NotImplementedError as e:
        print("cell-refused",str(e))
    else:
        p=peer.__closure__
        o=other.__closure__
        print("cells",cells is fn.__closure__,cells[0] is p[0],cells[1] is p[1],cells[0] is not o[0],cells[1] is not o[1],type(cells[0]).__name__)
        cells[0].cell_contents="retuned"
        cells[1].cell_contents={"count":10}
        print("shared",fn("write"),peer(),other("control"))
        del cells[0].cell_contents
        try: print(cells[0].cell_contents)
        except ValueError: print("empty")
        try: fn("missing")
        except NameError: print("name-error")
        cells[0].cell_contents="restored"
        print("restored",peer(),fn("done"))
    for label,f in (("zero-nested",zero),("zero-root",root)):
        try: print(label,f.__closure__ is None)
        except NotImplementedError as e: print(label,"refused",str(e))
    try: fn.__closure__=()
    except AttributeError: print("assign-readonly")
    try: del fn.__closure__
    except AttributeError: print("delete-readonly")
"""
SHARED_ENTRY="""import plugin
first,peer,zero=plugin.install("orders")
other,_,_=plugin.install("audit")
print("before",first("open"),peer(),other("open"),zero(),plugin.root_value())
print("owner",first.__globals__ is plugin.namespace,peer.__globals__ is first.__globals__,zero.__globals__ is first.__globals__)
read_cells(first,peer,other,zero,plugin.root_value)
"""
LEGACY_ENTRY="""import plugin
first,peer,zero=plugin.install("orders")
other,_,_=plugin.install("audit")
print("before",first("open"),peer(),other("open"),zero(),plugin.root_value())
read_cells(first,peer,other,zero,plugin.root_value)
"""
LEDGER="""epoch=0
old=None
peer=None
old_map=None
old_zero=None
"""
RETRY_ENTRY="""import ledger
try:
    import plugin
except ValueError:
    print("failed",ledger.epoch)
import plugin
old=ledger.old
fresh=plugin.first
print("before",old("open"),fresh("open"),ledger.peer(),plugin.peer())
print("maps",old.__globals__ is ledger.old_map,fresh.__globals__ is plugin.namespace,old.__globals__ is not fresh.__globals__)
try:
    oldcells=old.__closure__
    freshcells=fresh.__closure__
except NotImplementedError as e:
    print("cell-refused",str(e))
else:
    print("generations",oldcells is old.__closure__,oldcells[0] is ledger.peer.__closure__[0],oldcells[0] is not freshcells[0],oldcells[1] is not freshcells[1])
    oldcells[0].cell_contents="aged"
    oldcells[1].cell_contents={"count":20}
    print("mutated-old",old("tick"),ledger.peer(),fresh("tick"),plugin.peer())
    del oldcells[1].cell_contents
    try: ledger.peer()
    except NameError: print("old-empty")
    oldcells[1].cell_contents={"count":40}
    print("restored-old",old("done"),fresh("done"))
old.__globals__["version"]="old-changed"
print("global independent",old("last"),fresh("last"))
"""
def measure(label,cli,cp39,sha,files,entry,flags=()):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td); script=wd/"entry.py"; script.write_text(entry)
        for name,data in files.items():
            (wd/name).write_bytes(data)
            print("SOURCE",label,name,digest(wd/name),flush=True)
        p39=run([cp39,"-BS",script],env,wd)
        p312=run([sys.executable,"-BS",script],env,wd)
        print("CP39",label,p39.returncode,p39.stdout,p39.stderr,flush=True)
        print("CP312",label,p312.returncode,p312.stdout,p312.stderr,flush=True)
        assert (p39.returncode,p39.stdout,p39.stderr)==(p312.returncode,p312.stdout,p312.stderr)==(0,p312.stdout,b""),label
        jit=run([cli,"--native","run",script,*flags],env,wd)
        print("ACTUAL_JIT",label,jit.returncode,jit.stdout,jit.stderr,flush=True)
        assert jit.returncode==0 and jit.stderr==b"",label
        if label in ("owned_cells_shared","owned_cells_retry","legacy_cells"):
            assert jit.stdout==p312.stdout,(label,jit.stdout)
        elif label=="owned_cells_get_guard":
            assert jit.stdout==b"cells 2 True\nget-refused\n",jit.stdout
        elif label=="class_boundary":
            assert jit.stdout==b"call True\nclass-cell-refused\nreadonly\n"
        actual=(jit.returncode,jit.stdout,jit.stderr.splitlines()[-1:])
    def observed(p):
        got=(p.returncode,p.stdout,p.stderr.splitlines()[-1:])
        print("ACTUAL_MOVED",label,got,flush=True)
        return got==actual
    check(label,Path(cli),observed,sha,files,entry,cp39,verify_jit=False,flags_extra=flags)
if __name__=="__main__":
    cli,cp39,sha=sys.argv[1:]
    owned="version='active'\nnamespace=globals()\n"+FACTORY
    measure("owned_cells_shared",cli,cp39,sha,{"plugin.py":owned.encode()},PROBE+SHARED_ENTRY)
    legacy="version='active'\n"+FACTORY
    measure("legacy_cells",cli,cp39,sha,{"plugin.py":legacy.encode()},PROBE+LEGACY_ENTRY)
    retry="import ledger\nversion='old' if ledger.epoch==0 else 'new'\nnamespace=globals()\n"+FACTORY+"""first,peer,zero=install("orders")
if ledger.epoch==0:
    ledger.old=first
    ledger.peer=peer
    ledger.old_map=namespace
    ledger.old_zero=zero
    ledger.epoch=1
    raise ValueError("first")
"""
    measure("owned_cells_retry",cli,cp39,sha,{"plugin.py":retry.encode(),"ledger.py":LEDGER.encode()},RETRY_ENTRY)
    measure("owned_cells_get_guard",cli,cp39,sha,{"plugin.py":owned.encode()},"""import plugin
f,peer,zero=plugin.install("orders")
print("cells",len(f.__closure__),f.__globals__ is plugin.namespace)
try:
    print("get",f.__get__(0).__func__ is f)
except AttributeError:
    print("get-refused")
""")
    fixture=Path(__file__).resolve().parents[2]/"tests/fixtures/native_function_closure/class_boundary"
    measure("class_boundary",cli,cp39,sha,{"subject.py":(fixture/"subject.py").read_bytes()},(fixture/"entry.py").read_text(),["--instance-module","subject"])
    print("INSTANCE_CELL_REAL_RECEIPT_ACCEPTED",flush=True)
