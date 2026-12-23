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
    if label=="v14_combined":
        reason=rows["origin"]["environment_reason"]
        assert reason=="ordinary-direct-globals",reason
        chosen={"origin":reason}
    else:
        chosen={}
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
    captures={"v14_combined":{"make.<locals>.left":["value"],"make.<locals>.right":["value"]},
              "v14_classmethod":{},"v14_io":{}}[label]
    for name in sorted(rows):
        print("ACTUAL_PLAN",label,name,rows[name]["environment_reason"],regs[name],flush=True)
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
    if label=="v14_combined":
        assert any(m["method"]["name"].endswith("_bump") and m["method"]["signature_hex"]=="00010a0a" and m["body"] for m in methods.values())
    print("ACTUAL_REGISTRATIONS", label, regs, flush=True)





ORIGIN="""import state
import origin as current
label='old' if state.epoch==0 else 'new'
def fn(receiver=None): return label
current_env=globals()
if state.epoch==0:
    state.old_fn=fn
    state.old_mod=current
    state.old_env=current_env
    state.epoch=1
    raise ValueError('first')
"""
STATE="""old_fn=None
old_mod=None
old_env=None
epoch=0
"""
TYPED="""def bump(value:int)->int: return value+1
"""
COMBINED="""from types import MethodType
from functools import update_wrapper
from typed import bump
def make(value):
    def left(receiver,x=0): return value+x
    def right(receiver): return value
    return left,right
def mutations(label,obj):
    for value in (type(obj),None):
        try:
            obj.__class__=value
        except (TypeError,AttributeError,NotImplementedError) as e:
            print(label,type(e).__name__,str(e))
        else:
            print(label,"write-accepted")
    try:
        del obj.__class__
    except (TypeError,AttributeError,NotImplementedError) as e:
        print(label,type(e).__name__,str(e))
    else:
        print(label,"delete-accepted")
f,peer=make(11)
separate,_=make(23)
cell=f.__closure__[0]
saved=f.__get__
class Local: pass
Local.work=f
a=Local(); b=Local()
auto=a.work
f.__dict__["__class__"]="mask"
f.__self__="pretend"
f.note={"key":7}
explicit=saved(a)
print("legacy roots",f.__class__ is type(f),auto.__class__ is type(auto),explicit.__class__ is MethodType,auto.__func__ is f,auto.__self__ is a,b.work.__self__ is b)
print("legacy dict",auto.__dict__ is f.__dict__,vars(auto) is vars(f),auto.note is f.note,f.__dict__["__class__"],f.__self__)
print("cell",cell is peer.__closure__[0],cell is not separate.__closure__[0],saved==f.__get__,hash(saved)==hash(f.__get__))
cell.cell_contents=31
print("live",auto(1),explicit(2),peer(a),separate(a))
f.__get__="manual"
print("shadow",f.__get__,a.work.__self__ is a,saved(a)(3),a.work(3))
del f.__get__
print("unshadow",f.__get__(a)(4),f.__closure__[0] is cell)
mutations("legacy function",f)
mutations("legacy auto",auto)
print("mask still",f.__dict__.get("__class__","missing"))
def wrapper(x=0): return auto(x)
update_wrapper(wrapper,auto,assigned=("__name__","__self__"),updated=())
print("wrapped",wrapper.__wrapped__ is auto,wrapper.__self__ is a,wrapper(9),bump(41))
import state
try:
    import origin
except ValueError:
    print("first failed")
import origin
old=state.old_fn; fresh=origin.fn
print("owners",state.old_mod is not origin,old is not fresh,old(),fresh(),old.__globals__ is state.old_env,fresh.__globals__ is origin.current_env)
Local.old=old;Local.current=fresh
old.__dict__["__class__"]="old-mask"
fresh.__dict__["__class__"]="new-mask"
old.__self__="pretend-old"
old_bound=a.old;new_bound=b.current
print("instance roots",old.__class__ is type(old),fresh.__class__ is type(fresh),old_bound.__class__ is type(old_bound),new_bound.__class__ is type(new_bound))
print("instance binding",old_bound.__func__ is old,old_bound.__self__ is a,new_bound.__func__ is fresh,new_bound.__self__ is b,old_bound(),new_bound())
print("instance dict",vars(old_bound) is vars(old),vars(new_bound) is vars(fresh),old.__dict__["__class__"],fresh.__dict__["__class__"],old.__self__)
mutations("old function",old)
mutations("old auto",old_bound)
print("old mask still",old.__dict__.get("__class__","missing"))
old.__globals__["label"]="aged"
m=MethodType(old,a)
print("old maps",old_bound(),new_bound(),old.__globals__ is not fresh.__globals__,m.__class__ is MethodType,m.__self__ is a,m.__func__ is old,m())
for label,fn in (("old",old),("new",fresh)):
    try:
        print(label,"get",fn.__get__(a).__func__ is fn)
    except AttributeError:
        print(label,"get-refused")
    try:
        print(label,"closure",fn.__closure__ is None)
    except NotImplementedError:
        print(label,"closure-refused")
"""
IO="""from typing import IO
holder=IO()
f=IO.read
m=holder.read
print("io roots",f.__class__ is type(f),m.__class__ is type(m),m.__func__ is f,m.__self__ is holder,m() is None)
for name in ("__closure__","__get__","__dict__"):
    try:
        print("io read",name,getattr(f,name) is not None)
    except (NotImplementedError,AttributeError) as e:
        print("io read-refused",name,type(e).__name__,str(e))
for label,value in (("function",f),("bound",m)):
    try:
        value.__class__=type(value)
    except (NotImplementedError,AttributeError,TypeError) as e:
        print("io set-refused",label,type(e).__name__,str(e))
    else:
        print("io set-accepted",label)
    try:
        del value.__class__
    except (NotImplementedError,AttributeError,TypeError) as e:
        print("io del-refused",label,type(e).__name__,str(e))
    else:
        print("io del-accepted",label)
"""
CLASSMETHOD="class Owner:\n    @classmethod\n    def actual(cls, x=5):\n        return cls,x\n    @staticmethod\n    def plain(x=4):\n        return x+1\nclass Derived(Owner):\n    pass\na=Derived()\ncm=Derived.actual\nbm=a.actual\nsm=a.plain\nf=cm.__func__\nf.__self__=\"ordinary\"\nf.__dict__[\"__class__\"]=\"mask\"\nprint(\"class-receivers\",cm.__self__ is Derived,bm.__self__ is Derived,Owner.actual.__self__ is Owner)\nprint(\"class-source\",cm.__func__ is bm.__func__,cm.__func__ is Owner.actual.__func__,cm.__class__ is type(cm),f.__class__ is type(f),f.__self__,f.__dict__[\"__class__\"])\nprint(\"calls\",cm()[0] is Derived,bm()[1],sm(),sm is Owner.plain,sm.__class__ is type(sm))\nfor obj in (cm,f):\n    for v in (type(obj),None):\n        try:\n            obj.__class__=v\n        except TypeError as e:\n            print(type(e).__name__,str(e))\n    try:\n        del obj.__class__\n    except TypeError as e:\n        print(type(e).__name__,str(e))\ntry:\n    cm.__self__=Owner\nexcept AttributeError as e:\n    print(\"readonly-self\",str(e))\ntry:\n    del cm.__func__\nexcept AttributeError as e:\n    print(\"readonly-func\",str(e))\nprint(\"unchanged\",cm.__self__ is Derived,bm.__func__ is f,f.__dict__[\"__class__\"])\n"

def measure(label,cli,cp39,sha,files,source,arm):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td);entry=wd/"entry.py";entry.write_text(source)
        for n,b in files.items():(wd/n).write_bytes(b)
        cp=[run([py,"-BS",entry],env,wd) for py in (cp39,sys.executable)]
        for py,p in zip(("CP39","CP312"),cp):
            print(arm,py,label,p.returncode,p.stdout,p.stderr,flush=True)
            assert p.returncode==0 and p.stderr==b""
        assert cp[0].stdout.replace(b"heap types",b"mutable types")==cp[1].stdout,label
        native=run([cli,"--native","run",entry],env,wd)
        print(arm,"ACTUAL_JIT",label,native.returncode,native.stdout,native.stderr,flush=True)
        if arm=="v14" and label=="v14_combined":
            expected=cp[1].stdout
            for n in (b"old",b"new"):
                expected=expected.replace(n+b" get True\n",n+b" get-refused\n").replace(n+b" closure True\n",n+b" closure-refused\n")
            assert (native.returncode,native.stdout,native.stderr)==(0,expected,b""),(label,native.stdout,expected)
        if arm=="v14" and label=="v14_classmethod":
            assert (native.returncode,native.stdout,native.stderr)==(0,cp[1].stdout,b"")
        if label=="v14_io":
            assert native.returncode==0 and native.stderr==b"",label
            assert b"io roots True True True True True" in native.stdout
            for n in (b"__closure__",b"__get__",b"__dict__"):
                assert b"io read-refused "+n in native.stdout
            for l in (b"function",b"bound"):
                assert b"io set-refused "+l in native.stdout and b"io del-refused "+l in native.stdout
            assert b"accepted" not in native.stdout
        observed=(native.returncode,native.stdout,native.stderr.splitlines()[-1:])
    def same(p):
        got=(p.returncode,p.stdout,p.stderr.splitlines()[-1:])
        print(arm,"ACTUAL_MOVED",label,got,flush=True)
        return got==observed
    check(label,Path(cli),same,sha,files,source,cp39,verify_jit=False)
if __name__=="__main__":
    cli,cp39,sha=sys.argv[1:]
    arm=os.environ["ARM"]
    measure("v14_io",cli,cp39,sha,{},IO,arm)
    measure("v14_combined",cli,cp39,sha,{"origin.py":ORIGIN.encode(),"state.py":STATE.encode(),"typed.py":TYPED.encode()},COMBINED,arm)
    if arm=="v14":
        measure("v14_classmethod",cli,cp39,sha,{},CLASSMETHOD,arm)
    print("V14_CLASSROOT_OWNER_CROSS_MEASURED",arm,flush=True)
