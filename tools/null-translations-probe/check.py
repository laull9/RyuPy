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
    cold,=[m for m in d["methods"] if m["method"]["name"]=="__init_functions"]
    body=cold["body"]["instructions"]
    matches=[i for i,x in enumerate(body) if x.get("target",{}).get("owner")=="RyuPy.Runtime.PyNativeLocales" and x["target"]["name"]=="Configure"]
    if label=="shadow":
        assert not matches
        print("ACTUAL_LOCAL_SHADOW",label,flush=True)
        return
    i,=matches
    assert body[i-3]["opcode"]=="0xd0" and body[i-2]["target"]["owner"]=="System.Type" and body[i-2]["target"]["name"]=="GetTypeFromHandle"
    assert body[i-1]["opcode"]=="0x72" and body[i]["opcode"]=="0x28"
    token=int.from_bytes(bytes.fromhex(body[i-3]["operand_hex"]),"little")
    assert token>>24==2,hex(token)
    before=sys.argv;sys.argv=[str(decoder.with_name("pe_metadata.py")),str(pe)]
    try: md=runpy.run_path(sys.argv[0])
    finally: sys.argv=before
    rid=token&0xffffff
    row=md["tables"][2][rid-1]
    assert (md["string"](row[2]),md["string"](row[1]))==("RyuPy.Generated","Module"),(token,row)
    data=json.loads(body[i-1]["string"])
    assert data==EXPECTED_INVENTORY,data
    print("ACTUAL_FROZEN_GETTEXT",label,hex(token),"RyuPy.Generated.Module",data["owner"],[(x["language"],x["domain"],hashlib.sha256(bytes.fromhex(x["mo_hex"])).hexdigest()) for x in data["catalogs"]],flush=True)

def missing(p, name):
    return p.returncode==1 and not p.stdout and p.stderr.splitlines()[-1:]==[f"AttributeError: module 'gettext' has no attribute '{name}'".encode()]

def native_base_refusal(p):
    return p.returncode==1 and not p.stdout and p.stderr.splitlines()[-1:]==[b"NotImplementedError: runtime bases currently require an ordinary user class; special classes and metaclass protocols are not supported"]

def fixture(label, root, src):
    file=Path(__file__).parent/(label+".py")
    original=runpy.run_path(str(Path.cwd()/"tests/validation/gettext_native.py"))
    MO=original["MO"]
    records=[
        ("fr","messages",MO({"hello":"bonjour","empty":"","menu\4hello":"salut","file\0files":"fichier\0fichiers","menu\4file\0files":"fiche\0fiches"},plural="n > 1")),
        ("de","messages",MO({"hello":"hallo","second":"zweite","file\0files":"Datei\0Dateien"},endian=">")),
        ("fr","other",MO({"hello":"autre","file\0files":"un\0plusieurs"}))]
    records=records if label in {"catalog","nullcat","wrong_owner","shadow_wrong"} else []
    if label in {"catalog","wrong_owner"}: source=original["SOURCE"]
    elif label in {"shadow","shadow_wrong"}:
        source="import gettext\nprint(gettext.NullTranslations().gettext('hello'))\n"
        (src/"gettext.py").write_text("class NullTranslations:\n    def gettext(self,message): return 'local:'+message\n")
    else: source=file.read_text()
    inv={"schema_version":1,"owner":"missing" if label=="wrong_owner" else "__main__","catalogs":[dict(language=lang,domain=domain,mo_hex=data.hex()) for lang,domain,data in records]}
    options=[]
    if records:
        config=src/"locales.json";config.write_text(json.dumps(inv));options=["--native-locales",config]
    ambient=root/"ambient";ambient.mkdir()
    fake=ambient/"share/locale/fr/LC_MESSAGES/messages.mo";fake.parent.mkdir(parents=True)
    fake.write_bytes(MO({"hello":"ambient-decoy"}))
    return source,records,inv,options,ambient

def cp_env(cp, root, label, records, env):
    if not records:return env
    p=run([cp,"-IS","-c","import sys; print(sys.version_info[0],sys.version_info[1],sys.base_prefix,sep='|')"],root,env)
    assert p.returncode==0,p.stderr
    major,minor,base=p.stdout.decode().strip().split('|')
    prefix=root/("oracle-"+minor);(prefix/"lib").mkdir(parents=True)
    target=Path(base)/"lib"/("python"+major+"."+minor)
    assert target.is_dir()
    (prefix/"lib"/target.name).symlink_to(target,target_is_directory=True)
    for lang,domain,data in records:
        dest=prefix/"share/locale"/lang/"LC_MESSAGES"/(domain+".mo")
        dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    return dict(env,PYTHONHOME=str(prefix),PYTHONIOENCODING="utf-8")

def verify(label, cli, cp39, sha):
    global EXPECTED_INVENTORY
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_")) and k not in ("LANGUAGE","LC_ALL","LC_MESSAGES","LANG")}
    env.update(NO_COLOR="1",LANGUAGE="fr:de",LANG="C.UTF-8",PYTHONHASHSEED="0")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        root=Path(tmp);src=root/"original";src.mkdir();entry=src/"entry.py";dest=src/"out"
        source,records,EXPECTED_INVENTORY,opts,ambient=fixture(label,root,src);entry.write_text(source)
        if label in {"wrong_owner","shadow_wrong"}:
            p=run([cli,"--native","build",entry,"--onefile","-o",dest,*opts],ambient,env,timeout=300)
            print("INVENTORY_REFUSAL",label,p.returncode,p.stdout,p.stderr,flush=True)
            assert p.returncode!=0 and not list(dest.rglob("*.ilc.rsp")) and not list(dest.rglob("entry.dll"))
            reason="翻译目录 owner 必须是该产品实际发射的源码模块" if label=="wrong_owner" else "翻译清单仅供直接导入标准库 gettext 的纯原生源码图使用"
            assert reason.encode() in p.stderr,p.stderr
            return
        refs=[run([cp,"-BS",entry],ambient,cp_env(cp,root,label,records,env)) for cp in (cp39,sys.executable)]
        for p in refs: print("DUAL_CP",label,p.returncode,p.stdout,p.stderr,flush=True)
        assert all(p.returncode==0 and not p.stderr and p.stdout==refs[0].stdout for p in refs)
        expected=refs[0].stdout
        arm=os.environ["NULL_ARM"]
        if label in {"direct","chain","derived","nullcat"} and arm=="old":
            expected=lambda p:missing(p,"NullTranslations")
        if label=="derived" and arm=="candidate": expected=native_base_refusal
        if label=="missing_api": expected=b"False False False False\n"
        if label=="missing_install":
            assert expected==b"True\n"
            expected=b"False\n"
        if label=="cycle":
            assert expected==b"lookup RecursionError\nappend RecursionError\nrecovered hello\nlong hello\n"
            expected=b"lookup NotImplementedError\nappend NotImplementedError\nrecovered hello\nlong NotImplementedError\n"
        output([cli,"--native","run",entry,*opts],ambient,env,expected,label+"-"+arm+"-JIT")
        p=run([cli,"--native","build",entry,"--onefile","-o",dest,*opts],ambient,env,timeout=900)
        if p.returncode: raise AssertionError((label,p.returncode,p.stdout,p.stderr))
        assert entry.read_text()==source
        names={"__main__","gettext"} if label=="shadow" else {"__main__"}
        receipt=provenance(dest,dest/"entry.dist"/"entry",sha,label,names)
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        assert list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print("OneFile",label,json.dumps(receipt,sort_keys=True),flush=True)
        moved=root/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src)
        assert not src.exists() and list(moved.iterdir())==[binary] and digest(binary)==receipt["launcher_sha256"]
        assert binary.read_bytes()[:6]==b"\x7fELF\x02\x01"
        scratch=root/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANGUAGE="fr:de",LANG="C.UTF-8")
        output([binary],ambient,clean,expected,label+"-OneFile")
        audit(binary,root,ambient,clean,expected,label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]

if __name__=="__main__":
    cli,cp39,sha,label=sys.argv[1:]
    verify(label,str(Path(cli).resolve()),cp39,sha)
