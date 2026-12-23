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
        flags=[]
        if label=="class_boundary":
            resource=src/"resources.json"
            resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":"subject","files":[]}]}))
            flags=["--instance-module","subject","--resources",resource]
        subprocess.run([cli, "--native", "build", entry, "--onefile", "-o", dest,*flags],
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
    if label=="combined_generation":
        reason=rows["origin"]["environment_reason"]
        assert reason in {"ordinary-direct-globals","ordinary-published-before-failure","ordinary-recovery-may-reexecute","ordinary-retained-during-failing-cycle","ordinary-reflected-namespace"},reason
        chosen={"origin":reason}
    else:
        chosen={"owned":"ordinary-reflected-namespace"} if rows["owned"].get("getter") is None else {}
    guards=set()
    callable_guards={"producer"} if label=="failed_import" else set()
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
    # 解码真实签名初始化、Legacy代码来源、捕获顺序表及实际函数ctor的同一签名字段。
    captures={
        "function_get_descriptor":{},
        "lexical_boundary":{},
        "typed_control":{},
        "combined_owner":{"make.<locals>.left":["value"],"make.<locals>.right":["value"]},
        "combined_generation":{"make.<locals>.left":["value"],"make.<locals>.right":["value"]},
    }[label]
    if label=="combined_owner":
        print("ACTUAL_OWNED_PLAN",label,rows["owned"]["environment_reason"],regs["owned"],flush=True)
        if "owned" not in chosen:
            # The two original actual PE runs proved this exact third signature is Legacy.
            captures["make_owned.<locals>.read_owned"]=["value"]
    else:
        print("ACTUAL_GENERATION_OWNER_PLAN",rows["origin"]["environment_reason"],regs["origin"],flush=True)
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
    initialized=set();defined={};layouts={}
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
    assert len(actual)==len(layouts) and actual==captures,(label,actual,captures)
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
    if label=="typed_control":
        assert any(m["method"]["name"].endswith("_bump") and m["method"]["signature_hex"]=="00010a0a" and m["body"] for m in methods.values())
    print("ACTUAL_REGISTRATIONS", label, regs, flush=True)




if __name__=="__main__":
    cli,cp39,sha=sys.argv[1:]
    arm=os.environ["ARM"]
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    source="from types import MethodType\ndef make(value):\n    def left(receiver,x=0): return value+x\n    def right(receiver): return value\n    return left,right\nf,peer=make(11)\nfresh,_=make(23)\ng=f.__get__\ncell=f.__closure__[0]\nprint(\"shared\",cell is peer.__closure__[0],cell is not fresh.__closure__[0],g==f.__get__,hash(g)==hash(f.__get__))\nreceiver=0\nb=g(receiver)\nprint(\"bound\",b.__func__ is f,b.__self__ is receiver,b(1),peer(0))\ncell.cell_contents=31\nprint(\"live\",b(1),peer(0),fresh(0))\nf.__get__=\"manual\"\nprint(\"shadow\",f.__get__,g(0)(2),cell.cell_contents)\ndel f.__get__\nprint(\"unshadow\",f.__get__(0)(3),f.__closure__[0] is cell)\nfrom owned import read as owned_read,make_owned\nns=owned_read.__globals__\nns[\"value\"]=29\nnested=make_owned(17)\nprint(\"owned-call\",owned_read(0),nested(0),MethodType(owned_read,0)())\ndef probe(label,fn):\n    try:\n        method=fn.__get__(0)\n        print(label,\"get\",method.__func__ is fn,method())\n    except AttributeError:\n        print(label,\"get-refused\")\n    try:\n        cells=fn.__closure__\n        print(label,\"closure\",None if cells is None else cells[0].cell_contents)\n    except NotImplementedError:\n        print(label,\"closure-refused\")\nprobe(\"owned-root\",owned_read)\nprobe(\"owned-nested\",nested)\nowned_read.__get__=\"custom\"\nprint(\"owned-shadow\",owned_read.__get__)\ndel owned_read.__get__\ntry:\n    print(\"owned-unshadow\",owned_read.__get__(0)())\nexcept AttributeError:\n    print(\"owned-unshadow-refused\")\n"
    files={"owned.py":"value=19\ndef read(receiver): return value\ndef make_owned(value):\n    def read_owned(receiver): return value\n    return read_owned\n".encode()}
    expected="shared True True True True\nbound True True 12 11\nlive 32 31 23\nshadow manual 33 31\nunshadow 34 True\nowned-call 29 17 29\nowned-root get True 29\nowned-root closure None\nowned-nested get True 17\nowned-nested closure 17\nowned-shadow custom\nowned-unshadow 29\n".encode()
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td);entry=wd/"entry.py";entry.write_text(source)
        for name,data in files.items():(wd/name).write_bytes(data)
        for py in (sys.executable,cp39):output([py,"-BS",entry],wd,env,expected,arm+" CP")
        actual=run([cli,"--native","run",entry],env,wd)
        print(arm,"EXACT_ORIGINAL_JIT",actual.returncode,actual.stdout,actual.stderr,flush=True)
        observed=(actual.returncode,actual.stdout,actual.stderr.splitlines()[-1:])
    def same_failure_or_success(p):
        result=(p.returncode,p.stdout,p.stderr.splitlines()[-1:])
        print(arm,"EXACT_ORIGINAL_MOVED",result,flush=True)
        return result==observed
    check("combined_owner",Path(cli),same_failure_or_success,sha,files,source,cp39,verify_jit=False)
    print("ORIGINAL_OWNER_PLAN_AND_BEHAVIOR_MEASURED",arm,flush=True)
    if arm=="v12":
        source="from types import MethodType\ndef make(value):\n    def left(receiver,x=0): return value+x\n    def right(receiver): return value\n    return left,right\nf,peer=make(11)\nfresh,_=make(23)\ng=f.__get__\ncell=f.__closure__[0]\nprint(\"shared\",cell is peer.__closure__[0],cell is not fresh.__closure__[0],g==f.__get__,hash(g)==hash(f.__get__))\nreceiver=0\nb=g(receiver)\nprint(\"bound\",b.__func__ is f,b.__self__ is receiver,b(1),peer(0))\ncell.cell_contents=31\nprint(\"live\",b(1),peer(0),fresh(0))\nf.__get__=\"manual\"\nprint(\"shadow\",f.__get__,g(0)(2),cell.cell_contents)\ndel f.__get__\nprint(\"unshadow\",f.__get__(0)(3),f.__closure__[0] is cell)\nimport state\ntry:\n    import origin\nexcept ValueError:\n    print(\"first failed\")\nimport origin\nowned_old=state.old_fn\nowned_new=origin.fn\nprint(\"owners\",state.old_mod is not origin,owned_old is not owned_new,owned_old(),owned_new())\nprint(\"maps\",owned_old.__globals__ is state.old_env,owned_new.__globals__ is origin.current_env,owned_old.__globals__ is not owned_new.__globals__)\nreceiver=0\nprint(\"construct\",MethodType(owned_old,receiver).__func__ is owned_old,MethodType(owned_new,receiver).__self__ is receiver)\ndef probe(label,fn):\n    try:\n        method=fn.__get__(receiver)\n        print(label,\"get\",method.__func__ is fn,method.__self__ is receiver)\n    except AttributeError:\n        print(label,\"get-refused\")\n    try:\n        print(label,\"closure\",fn.__closure__ is None)\n    except NotImplementedError:\n        print(label,\"closure-refused\")\nprobe(\"old\",owned_old)\nprobe(\"new\",owned_new)\nowned_old.__get__=\"custom\"\nprint(\"owned-shadow\",owned_old.__get__)\ndel owned_old.__get__\ntry:\n    print(\"owned-unshadow\",owned_old.__get__(receiver).__func__ is owned_old)\nexcept AttributeError:\n    print(\"owned-unshadow-refused\")\n"
        files={"origin.py":"import state\nimport origin as current\nlabel='old' if state.epoch==0 else 'new'\ndef fn(): return label\ndef environment(): return globals()\ncurrent_env=globals()\nif state.epoch==0:\n    state.old_fn=fn\n    state.old_mod=current\n    state.old_env=current_env\n    state.epoch=1\n    raise ValueError('first')\n".encode(),"state.py":"old_fn=None\nold_mod=None\nold_env=None\nepoch=0\n".encode()}
        expected="shared True True True True\nbound True True 12 11\nlive 32 31 23\nshadow manual 33 31\nunshadow 34 True\nfirst failed\nowners True True old new\nmaps True True True\nconstruct True True\nold get True True\nold closure True\nnew get True True\nnew closure True\nowned-shadow custom\nowned-unshadow True\n".encode()
        native="shared True True True True\nbound True True 12 11\nlive 32 31 23\nshadow manual 33 31\nunshadow 34 True\nfirst failed\nowners True True old new\nmaps True True True\nconstruct True True\nold get-refused\nold closure-refused\nnew get-refused\nnew closure-refused\nowned-shadow custom\nowned-unshadow-refused\n".encode()
        with tempfile.TemporaryDirectory() as td:
            wd=Path(td);entry=wd/"entry.py";entry.write_text(source)
            for name,data in files.items():(wd/name).write_bytes(data)
            for py in (sys.executable,cp39):output([py,"-BS",entry],wd,env,expected,"combined_generation CP")
            output([cli,"--native","run",entry],wd,env,native,"combined_generation JIT")
        check("combined_generation",Path(cli),native,sha,files,source,cp39,verify_jit=False)
        print("V12_REAL_GENERATION_GET_CLOSURE_OWNER_ACCEPTED",flush=True)
