"""Scoped native POSIX lexical relative predicate. No filesystem containment claim."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
fixture=P(__file__).with_name("path-relative-case.py").read_text()
cli=root/"target/release/ryupy"
pins={"39":("3.9.25","b695768d11bb4ac1349626c25d68f3a7df1395ef","bdd0ea5f3971be2a30199df7138ad9f62b090247","e4adf18ce30f9f6f30823142d8f3594ddab8ed4b"),
"312":("3.12.13","c657b52d12b8ce4f1db1d921053ee08d3f2047c9","c9d90584c26b7d50552bdd77abb876f8d6a39fe4","d017f34b94f0dfd2c28c283db58f64d763170bf4")}
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def run(label,args,cwd,extra=None,timeout=240):
    env=dict(os.environ,PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH",None);env.pop("PYTHONHOME",None)
    env.update(extra or {})
    p=subprocess.run(list(map(str,args)),cwd=cwd,env=env,capture_output=True,timeout=timeout)
    for name,value in (("stdout",p.stdout),("stderr",p.stderr)):
        (proof/(label+"."+name+".raw")).write_bytes(value)
    print("RAW",label,p.returncode,repr(p.stdout),repr(p.stderr),hash_bytes(p.stdout),hash_bytes(p.stderr),flush=True)
    return p.returncode,p.stdout,p.stderr
oracles={}
print('STRICT_NATIVE_ONLY no foreign/provider objects, no lifecycle or metadata/registry claim; old controls separate',flush=True)
import re,textwrap
cases={name:textwrap.dedent(body) for name,body in re.findall(r'^(?:if|elif) CASE == "([^"]+)":\n(.*?)(?=^elif CASE|\Z)',fixture,re.M|re.S)}
selected={"shape","lexical","cwd_independent","pathlike_errors","pure_boundary","held_other_methods"}
assert set(cases)==selected
pathlib_blobs={"39":"1185a245739d76c48cfa805416f6af37a8204f1c","312":"02eb5c25981e31b9218de9c21e37de4ad2563ec2"}
probe="""import sys,os,pathlib,hashlib,json
p=pathlib.Path(pathlib.__file__);b=p.read_bytes()
print(json.dumps(dict(version=sys.version.split()[0],platform=os.name,source=str(p),origin=pathlib.__spec__.origin,blob=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest(),sha256=hashlib.sha256(b).hexdigest(),posix=pathlib.Path is not pathlib.PurePosixPath and isinstance(pathlib.Path('.'),pathlib.PosixPath))))
"""
for k,(ver,blob,c_blob,list_blob) in pins.items():
    py=work/("cp"+k)/"bin/python"
    rc,out,err=run("cp"+k+"-provenance",[py,"-IBS","-c",probe],work)
    rec=json.loads(out)
    assert rc==0 and not err and rec["version"]==ver and rec["blob"]==pathlib_blobs[k] and rec["platform"]=="posix" and rec["posix"],rec
    print("CP_PATHLIB_SOURCE_LOCK",k,pathlib_blobs[k],flush=True)
    for name,code in cases.items():
        folder=work/("cp"+k+"-"+name);folder.mkdir()
        script=folder/"entry.py";script.write_text(code)
        v=run("cp"+k+"-"+name,[py,"-IBS",script],folder)
        assert v[0]==0,v
        oracles[k,name]=v
        shutil.rmtree(folder)
for name in cases:print("CP_VERSION_EQUAL",name,oracles["39",name]==oracles["312",name],flush=True)
native_results={}
failures=[]
held={"pure_boundary":"8c8fb380e384e5808daaf1cdb8301375d42a31e9cc63dee8128f14f6fbdf5b70","held_other_methods":"24d05d3f3091d62dbd8da6cfdf35aeaa045aa64f63d57e7888f1270740282508"}
def check(mode,v):
    if v[0]!=0 or v[2]:return False
    if mode in held:return hash_bytes(v[1])==held[mode]
    if mode=="pathlike_errors":
        lines=v[1].splitlines()
        old=[b"old-construct str a",b"old-construct bytes NotImplementedError bytes paths are not supported yet",b"old-construct bad TypeError expected __fspath__() to return str or bytes",b"old-events ['fspath', 'fspath', 'fspath']"]
        unsupported=[label+b" NotImplementedError Path.is_relative_to supports only native str or Path" for label in (b"pathlike-str",b"pathlike-bytes",b"pathlike-bad",b"bytes",b"integer",b"none")]
        return len(lines)==14 and lines[:4]==old and lines[4:10]==unsupported and lines[10]==b"new-events []" and all(lines[i].startswith(prefix+b" TypeError ") for i,prefix in ((11,b"noarg"),(12,b"multi"),(13,b"keyword")))
    return all(v==oracles[k,mode] for k in pins)
def assess(mode,label,v):
    native_results[mode,label]=v
    ok=check(mode,v)
    print("PATH_LEXICAL_SCOPED",mode,label,ok,{k:v==oracles[k,mode] for k in pins},flush=True)
    if not ok:failures.append((mode,label))

def native(label,mode):
    assert mode in selected and "giant" not in label and "giant" not in mode
    folder=work/label;folder.mkdir()
    script=folder/"entry.py";script.write_text(cases[mode])
    print("SOURCE", label,hash_bytes(script.read_bytes()),"no source override",flush=True)
    for pic in ("0","1"):
        # Separate cwd for fixtures written at runtime.
        cwd=work/(label+"-jit"+pic);cwd.mkdir()
        v=run(label+"-jit"+pic,[cli,"--native","run",script,"-I",folder],cwd,{"RYUPY_PIC":pic})
        print("JIT_EXACT",label,pic,{k:v==oracles[k,mode] for k in pins},flush=True)
        assess(mode,"jit"+pic,v)
    out=work/(label+"-build")
    cwd=work/(label+"-buildcwd");cwd.mkdir()
    a=run(label+"-build",[cli,"--native",script,"--mode","standalone","-I",folder,"-o",out],cwd,timeout=1200)
    receipts={k:[str(p.relative_to(out)) for p in out.rglob(pattern)] for k,pattern in (("ilc","*.ilc.rsp"),("pe","*.dll"),("host","Host.csproj"),("exe","entry.dist/entry"))}
    print("AOT_PHYSICAL",label,json.dumps(receipts),flush=True)
    dist=out/"entry.dist"
    if a[0]!=0:
        assert not (dist/"entry").exists()
        print("AOT_REJECTED",label,"NO_PE_ILC",not receipts["ilc"] and not receipts["pe"],flush=True)
        assert not receipts["exe"]
        print("AOT_STATIC_WALL",mode,flush=True)
        return
    exe=dist/"entry";assert exe.is_file() and exe.read_bytes()[:4]==bytes([127,69,76,70])
    assert receipts["ilc"] and receipts["pe"] and receipts["host"]
    rsp,=list(out.rglob("*.ilc.rsp"))
    text=rsp.read_text(encoding="utf-8-sig")
    assert "RyuPy.Runtime.dll" in text and "entry.dll" in text and "RyuPy.CPython.dll" not in text and "libpython" not in text.lower()
    pe=next(p for p in out.rglob("entry.dll") if p.parent.name.startswith("attempt-"))
    assert pe.read_bytes()[:2]==b"MZ"
    print("PE_ILC_HASH",label,hash_bytes(pe.read_bytes()),hash_bytes(rsp.read_bytes()),flush=True)
    assert not any(p.suffix in (".py",".pyc") or "libpython" in p.name.lower() or p.name=="cpython-provider.json" for p in dist.rglob("*"))
    moved=work/(label+" moved");shutil.move(dist,moved)
    # Remove original fixture and all build products before moving the executable.
    shutil.rmtree(folder);shutil.rmtree(out)
    assert not folder.exists() and not out.exists()
    cwd=work/(label+"-movedcwd");cwd.mkdir()
    loader=work/(label+"-loader")
    v=run(label+"-moved",[moved/"entry"],cwd,{"PATH":"","PYTHONHOME":"/absent","PYTHONPATH":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(loader)})
    files=list(work.glob(loader.name+".*"));assert len(files)==1
    raw=b"".join(f.read_bytes() for f in files)
    assert b"transferring control" in raw and all(x not in raw.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython"))
    (proof/(label+"-loader.raw")).write_bytes(raw)
    print("MOVED_EXACT",label,{k:v==oracles[k,mode] for k in pins},"loader",hash_bytes(raw),flush=True)
    assess(mode,"moved",v)
for mode in cases:
    native("native-"+mode,mode)
print("SHAPE_EXISTING_CP_EXACT",all(native_results.get(("shape",arm))==oracles[k,"shape"] for arm in ("jit0","jit1","moved") for k in pins),flush=True)
assert set(native_results)=={(mode,arm) for mode in selected for arm in ("jit0","jit1","moved")}
print("PATH_LEXICAL_SCOPED_FAILURES",failures,flush=True)
assert not failures,failures
print("PATH_LEXICAL_SCOPED_COMPLETE_NOT_CONTAINMENT",flush=True)
