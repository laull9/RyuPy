"""Strict existing-module API baseline; CP originals pinned, no source override."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
fixture=P(__file__).with_name("case.py").read_text()
cli=root/"target/release/ryupy"
pins={
"39":("3.9.25",{"posixpath":"5daa6ef5f1260590e11551af81239800c72c1e6c","ntpath":"604a1bd8d7a4e576f23f378b41e4d5049bd1deba","urllib.parse":"fb8f7f1ea83ea57c0607d5e513710d31605fb820"}),
"312":("3.12.13",{"posixpath":"6306f14f53491b4f39ec652bef3edd32e2ca7f95","ntpath":"393d358b0afb8c3ee07b17e84f4d12aa0646111c","urllib.parse":"c72138a33ca6d4f3e20bbfc8a4a85a8983f3fa87"})}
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
import re,textwrap
cases={}
for name,body in re.findall(r'^(?:if|elif) CASE == "([^"]+)":\n(.*?)(?=^elif CASE|\Z)',fixture,re.M|re.S):
    cases[name]=textwrap.dedent(body)
assert set(cases)=={"posix_str","posix_boundaries","nt_oracle","url_ascii","url_boundaries","old_guards"},cases.keys()
probe="""import sys, os, posixpath, ntpath, urllib.parse, pathlib, hashlib, json
mods={}
for m in (posixpath,ntpath,urllib.parse):
    p=pathlib.Path(m.__file__);b=p.read_bytes()
    mods[m.__name__]=dict(source=str(p),origin=m.__spec__.origin,sha256=hashlib.sha256(b).hexdigest(),blob=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest())
print(json.dumps(dict(version=sys.version.split()[0],platform=sys.platform,os_path_is_posix=os.path is posixpath,modules=mods)))
"""
for k,(ver,blobs) in pins.items():
    py=work/("cp"+k)/"bin/python"
    rc,out,err=run("cp"+k+"-provenance",[py,"-IBS","-c",probe],work)
    rec=json.loads(out)
    assert rc==0 and not err and rec["version"]==ver and rec["platform"].startswith("linux") and rec["os_path_is_posix"] and {n:v["blob"] for n,v in rec["modules"].items()}==blobs,rec
    for name,code in cases.items():
        folder=work/("cp"+k+"-"+name);folder.mkdir()
        script=folder/"entry.py";script.write_text(code)
        v=run("cp"+k+"-"+name,[py,"-IBS",script],folder)
        assert v[0]==0 and v[2]==b"",v
        oracles[k,name]=v
for name in cases:print("CP_VERSION_EQUAL",name,oracles["39",name]==oracles["312",name],flush=True)
def native(label,mode):
    folder=work/label;folder.mkdir()
    script=folder/"entry.py";script.write_text(cases[mode])
    print("SOURCE", label,hash_bytes(script.read_bytes()),"no source override",flush=True)
    for pic in ("0","1"):
        # Separate cwd for fixtures written at runtime.
        cwd=work/(label+"-jit"+pic);cwd.mkdir()
        v=run(label+"-jit"+pic,[cli,"--native","run",script,"-I",folder],cwd,{"RYUPY_PIC":pic})
        print("JIT_EXACT",label,pic,{k:v==oracles[k,mode] for k in pins},flush=True)
    out=work/(label+"-build")
    cwd=work/(label+"-buildcwd");cwd.mkdir()
    a=run(label+"-build",[cli,"--native",script,"--mode","standalone","-I",folder,"-o",out],cwd,timeout=1200)
    receipts={k:[str(p.relative_to(out)) for p in out.rglob(pattern)] for k,pattern in (("ilc","*.ilc.rsp"),("pe","*.dll"),("host","Host.csproj"),("exe","entry.dist/entry"))}
    print("AOT_PHYSICAL",label,json.dumps(receipts),flush=True)
    dist=out/"entry.dist"
    if a[0]!=0:
        assert not (dist/"entry").exists()
        print("AOT_REJECTED",label,"NO_PE_ILC",not receipts["ilc"] and not receipts["pe"],flush=True);return
    exe=dist/"entry";assert exe.is_file() and exe.read_bytes()[:4]==bytes([127,69,76,70])
    assert receipts["ilc"] and receipts["pe"]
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
for mode in cases:
    if mode!="nt_oracle":native("native-"+mode,mode)
print("EXISTING_MODULE_APIS_DIAGNOSTIC_COMPLETE_NOT_COMPATIBILITY",flush=True)
