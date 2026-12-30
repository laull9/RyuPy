"""Strict native original MIME closure next-wall diagnostic; original CPython source never rewritten."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
cli=root/"target/release/ryupy"
pins={
"39":("3.9.25",{"posixpath":"5daa6ef5f1260590e11551af81239800c72c1e6c","genericpath":"ad8d47b41d4ce6e1376c6cb2272a4f0a1a403948","mimetypes":"58ace01b41ab1de0f92c0a34ea43ed19b0993e8d"}),
"312":("3.12.13",{"posixpath":"6306f14f53491b4f39ec652bef3edd32e2ca7f95","genericpath":"233f7a3c67d11099e874d2ca3b79c4a3c5d2de22","mimetypes":"814b3f9c9f9ecc18bb2469784c73c7be38049f8c"})}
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
sources={}
oracles={}
fixture=P(__file__).with_name("mime.py").read_text()
cases={mode:fixture.replace("MODE",repr(mode)) for mode in ("deterministic","host")}
probe="""import sys, posixpath, genericpath, mimetypes, pathlib, hashlib, json
mods={}
for m in (posixpath,genericpath,mimetypes):
    p=pathlib.Path(m.__file__);b=p.read_bytes()
    mods[m.__name__]=dict(source=str(p),origin=m.__spec__.origin,sha256=hashlib.sha256(b).hexdigest(),blob=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest())
print(json.dumps(dict(version=sys.version.split()[0],modules=mods,knownfiles=[dict(path=n,sha256=hashlib.sha256(pathlib.Path(n).read_bytes()).hexdigest() if pathlib.Path(n).is_file() else None) for n in mimetypes.knownfiles])))
"""
receipts={}
for k,(ver,blobs) in pins.items():
    py=work/("cp"+k)/"bin/python"
    rc,out,err=run("cp"+k+"-provenance",[py,"-IBS","-c",probe],work)
    rec=json.loads(out)
    assert rc==0 and not err and rec["version"]==ver and {n:v["blob"] for n,v in rec["modules"].items()}==blobs,rec
    receipts[k]=rec
    sources[k]={n:P(v["source"]).read_bytes() for n,v in rec["modules"].items()}
    for name,code in cases.items():
        folder=work/("cp"+k+"-"+name);folder.mkdir()
        script=folder/"entry.py";script.write_text(code)
        v=run("cp"+k+"-"+name,[py,"-IBS",script],folder)
        assert v[0]==0 and v[2]==b"",v
        oracles[k,name]=v
def native(label,k,mode,source):
    all_exact=True
    folder=work/label;folder.mkdir()
    script=folder/"entry.py";script.write_text(cases[mode])
    if source is not None:
        for name,data in source.items():(folder/(name+".py")).write_bytes(data)
    print("SOURCE", label,hash_bytes(script.read_bytes()),{n:hash_bytes(data) for n,data in (source or {}).items()},flush=True)
    for pic in ("0","1"):
        # Separate cwd for fixtures written at runtime.
        cwd=work/(label+"-jit"+pic);cwd.mkdir()
        v=run(label+"-jit"+pic,[cli,"--native","run",script,"-I",folder],cwd,{"RYUPY_PIC":pic})
        print("JIT_EXACT",label,pic,{version:v==oracles[version,mode] for version in pins},flush=True)
        all_exact=all_exact and v==oracles[k,mode]
    out=work/(label+"-build")
    cwd=work/(label+"-buildcwd");cwd.mkdir()
    a=run(label+"-build",[cli,"--native",script,"--mode","standalone","-I",folder,"-o",out],cwd,timeout=1200)
    receipts={k:[str(p.relative_to(out)) for p in out.rglob(pattern)] for k,pattern in (("ilc","*.ilc.rsp"),("pe","*.dll"),("host","Host.csproj"),("exe","entry.dist/entry"))}
    print("AOT_PHYSICAL",label,json.dumps(receipts),flush=True)
    dist=out/"entry.dist"
    if a[0]!=0:
        assert not (dist/"entry").exists()
        print("AOT_REJECTED",label,"NO_PE_ILC",not receipts["ilc"] and not receipts["pe"],flush=True);return False
    exe=dist/"entry";assert exe.is_file() and exe.read_bytes()[:4]==bytes([127,69,76,70])
    assert receipts["ilc"] and receipts["pe"]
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
    files=list(work.glob(loader.name+".*"));assert files
    raw=b"".join(f.read_bytes() for f in files)
    assert b"transferring control" in raw and all(x not in raw.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython"))
    print("MOVED_EXACT",label,{k:v==oracles[k,mode] for k in pins},"loader",hash_bytes(raw),flush=True)
    return all_exact and v==oracles[k,mode]
for k in pins:
    good=native("mime-closure-"+k,k,"deterministic",sources[k])
    if good:
        py=work/("cp"+k)/"bin/python"
        rc,out,err=run("cp"+k+"-host-before-native",[py,"-IBS","-c",probe],work)
        assert rc==0 and not err and json.loads(out)==receipts[k]
        native("mime-host-"+k,k,"host",sources[k])
        rc,out,err=run("cp"+k+"-host-after-native",[py,"-IBS","-c",probe],work)
        assert rc==0 and not err and json.loads(out)==receipts[k]
    else:
        print("MIME_HOST_NATIVE_UNREACHED",k,flush=True)
print("MIME_CLOSURE_DIAGNOSTIC_COMPLETE_NOT_COMPATIBILITY",flush=True)
