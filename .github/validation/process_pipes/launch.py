"""消费两个真实 Guest PE，JIT apphost / 静态 ILC 分开发布；外部验收工具不随包。"""
from pathlib import Path
import json,os,secrets,shutil,subprocess,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from oracle import prepare
from supervise import check, sha, snapshot

if not __debug__ or sys.version_info[:3]!=(3,12,13) or sys.platform!="linux" or os.uname().machine!="x86_64":
    raise RuntimeError("需要 Linux x64 固定版本和开启断言")
G=Path(os.environ["PIPE_GATE_DIR"]).resolve(strict=True)
E=Path(os.environ["E"]).resolve(strict=True)
dotnet=Path(os.environ["DOTNET_ROOT"])/"dotnet"
runtime=Path(os.environ["PIPE_RUNTIME"]).resolve(strict=True)
audit=G/"inspect/Inspect.dll"
assert (runtime/"RuntimeDependencies.props").is_file() and audit.is_file()
def record(d):
    print(json.dumps(d,ensure_ascii=False,sort_keys=True),flush=True)

def inspect(role,f,init):
    result=subprocess.run([dotnet,audit,role,f,init],timeout=60,check=True,capture_output=True)
    assert not result.stderr and sha(f).upper().encode() in result.stdout
    record(dict(checked=f.name,role=role,pe=result.stdout.decode()))

def reject(file,init,reason,*options):
    result=subprocess.run([dotnet,audit,"guest",file,init,*options],timeout=60,capture_output=True)
    assert result.returncode==2 and result.stderr.startswith(reason.encode()),(file,result.returncode,result.stderr[:240])
    record(dict(negative=file.name,variant=list(options),reason=result.stderr.decode().strip()))

def verify(unit,lines,guest,lib):
    files={}
    for text in lines:
        name=text.strip().strip('"')
        is_ref=name.startswith("-r:")
        path=Path(name.removeprefix("-r:").strip('"'))
        if path.name not in ("Guest.dll","RyuPy.Runtime.dll","Owner.dll"):
            if path.name=="RyuPy.CPython.dll":raise ValueError("unexpected provider")
            continue
        if path.name in files or is_ref!=(path.name!="Owner.dll"):raise ValueError("ambiguous input")
        item=unit/path
        # SDK 命令行的相对路径只以真实工作目录解析。不能按同名搜索磁盘。
        if item.is_symlink():raise ValueError("symlink")
        files[path.name]=item.resolve(strict=True)
    if files.get("Guest.dll")!=guest or files.get("RyuPy.Runtime.dll")!=lib:
        raise ValueError("unexpected input")
    if "Owner.dll" not in files or not files["Owner.dll"].is_relative_to(unit/"obj"):
        raise ValueError("unexpected host")
    return files

def ilc(unit,guest,lib,init):
    rsp,=(unit/"obj/Release/net10.0/linux-x64/native").glob("*.ilc.rsp")
    lines=rsp.read_text(encoding="utf-8-sig").splitlines()
    refs=verify(unit,lines,guest,lib)
    for tampered in [lines+["-r:"+str(guest)],lines+["-r:"+str(lib)],
                     [x for x in lines if "Guest.dll" not in x],
                     [x.replace(str(guest),str(unit/"Control.dll")) for x in lines],
                     lines+["-r:RyuPy.CPython.dll"]]:
        try:verify(unit,tampered,guest,lib)
        except (ValueError,FileNotFoundError):continue
        raise RuntimeError("未识别 ILC 引用篡改")
    inspect("owner",refs["Owner.dll"],init)
    shutil.copyfile(rsp,E/"Owner.ilc.rsp")
    paths={str(p):sha(p) for p in refs.values()}
    record(dict(rsp=sha(rsp),ilc=paths))
    return paths

def build(unit,*arguments):
    subprocess.run([dotnet,*arguments,"--disable-build-servers"],cwd=unit,check=True,timeout=1800)

def outsider(jit):
    other=G/"outsider"
    other.mkdir()
    for name in ("Embed.cs","Embed.csproj"):
        shutil.copyfile(HERE/name,other/name)
    build(other,"build","Embed.csproj","-c","Release","-p:OwnerDir="+str(jit),"-o","isolated")
    assert sha(other/"isolated/Owner.dll")==sha(jit/"Owner.dll")
    p=subprocess.run([dotnet,other/"isolated/Embed.dll"],capture_output=True,input=b"",
                     env=dict(PATH="",DOTNET_ROOT=str(dotnet.parent)),timeout=20)
    assert (p.returncode,p.stdout,p.stderr)==(80,b"",b""),(p.returncode,p.stderr[:350])
    record(dict(arm="jit",mode="different_entry_assembly",rc=80))

def publish(arm,ref):
    unit=G/arm
    native=arm=="aot"
    guest=unit/"Guest.dll"
    lib=runtime/"RyuPy.Runtime.dll"
    init=(unit/"init.txt").read_text()
    assert init in ("base","full")
    inspect("guest",guest,init)
    inspect("old",unit/"Control.dll",init)
    assert sha(guest)!=sha(unit/"Control.dll")
    reject(guest,init,"wrong init","bad-name")
    reject(unit/"Control.dll",init,"wrong init")
    reject(audit,init,"assembly")
    # 每个测试构建形态独立随机凭证，摘要在受信静态模板内；不对抗同 UID 恶意宿主。
    key=secrets.token_bytes(32)
    from hashlib import sha256
    src=(HERE/"Owner.cs.in").read_text()
    assert src.count("__DIGEST__")==src.count("__DYNAMIC__")==1
    if arm=="markdown":
        src=src.replace("__MODES__",'"ascii" or "latin-1"').replace("__ARGV__",'["-e",a[0],"-o","html"]')
    else:
        src=src.replace("__MODES__",'"raw" or "boundary" or "broken" or "final" or "replace-out" or "replace-err" or "embed"')
        src=src.replace("__ARGV__",'[a[0]]')
    (unit/"Owner.cs").write_text(src.replace("__DYNAMIC__",str(not native).lower())
                                  .replace("__DIGEST__",sha256(key).hexdigest()))
    shutil.copyfile(HERE/"Owner.csproj",unit/"Owner.csproj")
    inputs={str(f):sha(f) for f in [unit/"Owner.cs",unit/"Owner.csproj",guest,unit/"Control.dll",lib]}
    dest=unit/"published"
    build(unit,"publish","Owner.csproj","-c","Release","-r","linux-x64","-o",dest,
          "-p:RuntimeDir="+str(runtime),"-p:GuestDir="+str(unit),"-p:PublishAot="+str(native).lower(),
          "-p:SelfContained="+str(native).lower(),"-bl:"+str(unit/"publish.binlog"))
    assert not any(f.suffix in (".py",".pyc",".pyo") or "libpython" in f.name.lower()
                   or "RyuPy.CPython" in f.name for f in dest.rglob("*"))
    assert (dest/"Owner").read_bytes()[:4]==b"\x7fELF"
    if native:
        assert not list(dest.rglob("*.dll"))
        inputs.update(ilc(unit,guest,lib,init))
        needed=subprocess.check_output(["readelf","-d",dest/"Owner"])
        assert all(s not in needed for s in [b"libpython",b"libcoreclr",b"libclrjit"])
        (E/"needed.txt").write_bytes(needed)
    else:
        assert sha(dest/"Guest.dll")==sha(guest) and sha(dest/"RyuPy.Runtime.dll")==sha(lib)
        inspect("owner",dest/"Owner.dll",init)
    before=snapshot(dest)
    record(dict(arm=arm,publication=before,source_inputs=inputs))
    assert all(sha(Path(f))==v for f,v in inputs.items())
    out=G/("搬迁 验收 "+arm)
    dest.rename(out)
    assert not dest.exists() and snapshot(out)==before
    if arm=="markdown":
        from supervise import launch
        for name in ("ascii","latin-1"):
            launch("jit",out,before,name,key,0,ref,record,data="é漢🙂\n".encode())
    else:
        check(arm,out,before,key,ref,record)
    assert all(sha(Path(f))==v for f,v in inputs.items())
    if arm=="jit":outsider(out)

if sys.argv[1:]==["markdown"]:
    from md import reference
    publish("markdown",reference(G,record))
    record(dict(scope="Markdown-3.5.2-test-host-jit",raw_encodings=2,product_pass=False))
    raise SystemExit(0)
assert sys.argv[1:]==[]
ref=prepare(G,record)
for arm in ("jit","aot"):
    publish(arm,ref)
record(dict(scope="test-host-only",per_arm=dict(exact_output=3,partial_terminal_format=1,rejections=8),
            cli_default_changed=False,product_pass=False))
