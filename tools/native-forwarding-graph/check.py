"""A/B: default JIT and native Linux x64, existing explicit mode, no case-specific compiler logic."""
from pathlib import Path
import os,sys,tempfile,importlib.util,hashlib,subprocess,runpy
BASE,NEW,OLD,CP39,CP312,NEWRT,OLDRT,OUT=(Path(s).resolve(strict=True) for s in sys.argv[1:])
spec=importlib.util.spec_from_file_location("gate",BASE/"tests/validation/native/frozen_disjoint/aot.py")
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate);gate.STEM="entry"
import ast,re,struct,shutil,json,xml.etree.ElementTree as ET
f=runpy.run_path(str(BASE/"tests/aot/ordinary_mi/forwarding_controls.py"))
def keys(sample):return f["keys"](sample)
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
def audit(pe,sample,label,result,modules):
    imports={}
    import json
    q=subprocess.run([CP312,"-B",BASE/"tests/validation/source_provenance/ci/read_pe_decoder.py",pe,"old","actual-source-graph"],capture_output=True,timeout=180)
    assert q.returncode==0,(sample,q.stderr[-500:])
    m=json.loads(q.stdout);assert m["sha256"]==hashlib.sha256(pe.read_bytes()).hexdigest()
    methods={f["token"]:f for f in m["methods"]};[cold]=[f for f in methods.values() if f["method"]["name"]=="__init_functions"]
    ins=cold["body"]["instructions"];signed=[];registered=set();seen=set()
    for i,node in enumerate(ins):
        ref=node.get("target",{})
        if node["opcode"]!="0x28" or ref.get("owner")!="RyuPy.Runtime.PyModules" or ref.get("name")!="RegisterSourceLocated":continue
        first=ins[i-16];fp=ins[i-8];ctor=ins[i-7];assert first["opcode"]=="0x72" and fp["opcode"]=="0xfe06" and ctor["target"]["owner"]=="RyuPy.Runtime.PyModuleInit"
        name=first["string"];assert name not in registered;registered.add(name)
        entry=methods[fp["token"]];body=entry["body"]["instructions"]
        if name!="__main__": imports[name]=check_imports(name,body,files[name])
        for j,op in enumerate(body):
            rr=op.get("target",{})
            if rr.get("owner")!="RyuPy.Runtime.PyOps" or rr.get("name")!="PrepareSiblingClass":continue
            assert op["opcode"]=="0x28" and body[j-1]["opcode"]=="0x72";proof=body[j-1]["string"]
            assert proof.startswith("@linked:@live:"+name+"#"),(name,proof)
            signed.append(proof[len("@linked:@live:"):]);seen.add((entry["token"],j))
    count=sum(1 for f in methods.values() for op in (f.get("body") or {}).get("instructions",[]) if op.get("target",{}).get("owner")=="RyuPy.Runtime.PyOps" and op["target"].get("name")=="PrepareSiblingClass")
    assert len(seen)==count==len(signed) and set(signed)==keys(sample) and len(signed)==len(set(signed)) and registered==modules,(sample,registered,modules,signed,keys(sample))
    (result/"actual-class-edges.json").write_text(json.dumps({"modules":sorted(registered),"ordered_edges":signed,"actual_named_captures":imports},indent=2))
def obs(cmd,cwd,sink,env=None):
    p=subprocess.run(cmd,cwd=cwd,env=env,timeout=1800,capture_output=True)
    for suffix,data in [("out",p.stdout),("err",p.stderr),("exit",str(p.returncode).encode())]:
        (sink.parent/(sink.name+"."+suffix)).write_bytes(data)
    return (p.returncode,p.stdout,p.stderr)
def make(files,d):
    d.mkdir()
    for name,code in files.items():(d/(name+".py")).write_text(code)
def verify(value,cp,expected):
    if isinstance(expected,bytes):
        assert value[0]==1 and value[1]==expected and b"linked diamond requires exact committed classes from current compiled module executions" in value[2] and value[2].splitlines()[-1:]==[b"NotImplementedError: linked diamond requires exact committed classes from current compiled module executions"],(value,expected)
    else: assert expected is None and value==cp,(value,cp,expected)
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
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
    # audit() separately decodes actual registrations, original import calls and class constructor locations.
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
    pack = BASE / "runtime" / "RyuPy.OneFile"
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



def native(label,cli,runtime,files,sample,cp,expect,base):
    result=base/label;result.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        with tempfile.TemporaryDirectory(dir=root) as st:
            work=Path(st)/"source";make(files,work)
            out=work/"out"
            b=obs([cli,"--native","build",work/"entry.py","--onefile","-o",out],work,result/"build")
            if expect=="static":
                assert b[0]==1 and b"E0100" in b[2] and "多继承C3".encode() in b[2] and not list(out.rglob("*.dll")) and not list(out.rglob("*.rsp")),(sample,b)
                print("STATIC_NO_EMISSION",sample,flush=True);return
            assert b[0]==0,(label,sample,b[2][-1400:])
            exe=gate.inspect(out,"onefile",b[2],runtime,(set(files)-{"entry"})|{"__main__"},result)
            pe,=(out/"entry.build").glob("attempt-*/entry.dll")
            receipt=provenance(out,(out/"entry.dist"/"entry"),digest(runtime),label,set(files))
            receipt.update(verify_payload(out/"entry.dist",exe,work/"replay",os.environ.copy()))
            (result/"publication-receipt.json").write_text(json.dumps(receipt,sort_keys=True))
            business=pe.read_bytes()
            audit(pe,sample,label,result,(set(files)-{"entry"})|{"__main__"})
            (result/"business-pe.sha256").write_text(hashlib.sha256(business).hexdigest())
            dest=root/"仅搬迁 单文件";exe.parent.rename(dest)
        assert not work.exists() and list(dest.iterdir())==[dest/"entry"]
        empty=root/"blank";empty.mkdir()
        env=dict(HOME=str(empty),TMPDIR=str(empty),PATH="",PYTHONPATH="/absent",PYTHONHOME="/absent",DOTNET_ROOT="/absent",LC_ALL="C.UTF-8")
        value=obs([dest/"entry"],empty,result/"onefile",env)
        verify(value,cp,expect)
        traces=root/"trace";traces.mkdir()
        alt=obs([dest/"entry"],empty,result/"loader-run",dict(env,LD_DEBUG="libs,files",LD_DEBUG_OUTPUT=str(traces/"loader")))
        data=b"".join(p.read_bytes() for p in traces.glob("loader.*"))
        assert alt==value and data.count(b"transferring control: ")==2 and not any(k in data.lower() for k in gate.DENY)
        (result/"loader.log").write_bytes(data)
        print("NATIVE_ORDERED_DAG",label,sample,"exact" if expect is None else "explicit-owner-refusal",value[0],hashlib.sha256(value[1]).hexdigest(),flush=True)

case=os.environ["SAMPLE"]; assert case in f["CASES"]; files=f["graph"](case)
base=OUT/case;base.mkdir()
with tempfile.TemporaryDirectory() as td:
    work=Path(td)/"source";make(files,work)
    checked=[obs([cp,"-IBS","-c","import sys;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],work,base/n) for cp,n in ((CP39,"cp39"),(CP312,"cp312"))];cp=checked[0]
    assert checked[1]==cp and cp[0]==0 and cp[1] and cp[2]==b"",(case,checked)
    old=obs([OLD,"--native","run",work/"entry.py"],work,base/"old-jit");new=obs([NEW,"--native","run",work/"entry.py"],work,base/"new-jit")
    assert old==new==cp,(case,old,new,cp)
    print("JIT",case,"CP39+CP312 exact",flush=True)
native("baseline",OLD,OLDRT,files,case,cp,"static",base)
native("candidate",NEW,NEWRT,files,case,cp,f["expect"](case),base)
