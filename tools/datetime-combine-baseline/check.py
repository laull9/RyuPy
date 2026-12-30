"""Strict native datetime.combine value/call scope; unchanged baseline and independent old metadata control."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
fixture=P(__file__).with_name("case.py").read_text()
cli=root/"target/release/ryupy"
pins={"39":("3.9.25","51c704994bcd47a76be9fe08c07d47ab59153749","51f363d8594ec08f5856294aa4b7e062dd0221a6"),
"312":("3.12.13","a33d2d724cb33d25ee591b7e39fb2129d3a4dd9a","eb144cfdecfd5be38f3a5049eb40f95f1f903cc9")}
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
print('STRICT_NATIVE_ONLY no actual foreign objects/provider tested; duck lookalikes only; old datetime subclass boundary separately labeled',flush=True)
import re,textwrap
cases={}
for name,body in re.findall(r'^(?:if|elif) CASE == "([^"]+)":\n(.*?)(?=^elif CASE|\Z)',fixture,re.M|re.S):
    cases[name]=textwrap.dedent(body)
assert set(cases)=={"values","callbacks","metadata","errors","old_guards","old_subclasses"},cases.keys()
cases["old_metadata"]=P(__file__).with_name("old-metadata.py").read_text()
old_oracle_hashes={"values":"a81f974af1d7bf03d2a893a79313059f3e76fbd8158d7f263dd6ed8bc917f1de",
"callbacks":"8cf5e452adfd9d5a48aab33459090b9cca8e94c7a0c9a481ffd5f22bf912c06e",
"errors":"f91732e2bad585ff217af65626a5f3297e658a96dcebb8972151890e8010e520",
"metadata":"038417d8656f2c0d595ed0482a1efe8ae498ae2ac8a633f2a3c5dd1ff6afc498",
"old_guards":"3bcdd774990ffb253b8221113b5db9b26fed1346c3f4649f3d8299bad0f6ead9"}
old_subclass_hashes={"39":"d573e9d64a02a1b603094f53f9db7dbbd7a8db56967ff37b22e74f64b9d04ae8",
"312":"1e06a2454fc4d9b41c82c0e63f175a22d86e6cf82ece1b659c41da9bc3544700"}
actuals={}
probe="""import sys,datetime,_datetime,pathlib,hashlib,json
p=pathlib.Path(datetime.__file__);b=p.read_bytes()
print(json.dumps(dict(version=sys.version.split()[0],source=str(p),origin=datetime.__spec__.origin,blob=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest(),sha256=hashlib.sha256(b).hexdigest(),actual_c_builtin=datetime.datetime is _datetime.datetime and datetime.date is _datetime.date and datetime.time is _datetime.time,c_origin=_datetime.__spec__.origin)))
"""
for k,(ver,blob,c_blob) in pins.items():
    py=work/("cp"+k)/"bin/python"
    rc,out,err=run("cp"+k+"-provenance",[py,"-IBS","-c",probe],work)
    rec=json.loads(out)
    assert rc==0 and not err and rec["version"]==ver and rec["blob"]==blob and rec["actual_c_builtin"] and rec["c_origin"] not in (None,"frozen"),rec
    print("CP_DATETIME_SOURCE_LOCK",k,blob,c_blob,flush=True)
    for name,code in cases.items():
        folder=work/("cp"+k+"-"+name);folder.mkdir()
        script=folder/"entry.py";script.write_text(code)
        v=run("cp"+k+"-"+name,[py,"-IBS",script],folder)
        assert v[0]==0 and v[2]==b"",v
        if name in old_oracle_hashes:assert hash_bytes(v[1])==old_oracle_hashes[name],(name,v)
        if name=="old_subclasses":assert hash_bytes(v[1])==old_subclass_hashes[k],v
        oracles[k,name]=v
        shutil.rmtree(folder)
for name in cases:print("CP_VERSION_EQUAL",name,oracles["39",name]==oracles["312",name],flush=True)
def native(label,mode):
    folder=work/label;folder.mkdir()
    script=folder/"entry.py";script.write_text(cases[mode])
    print("SOURCE", label,hash_bytes(script.read_bytes()),"no source override",flush=True)
    for pic in ("0","1"):
        # Separate cwd for fixtures written at runtime.
        cwd=work/(label+"-jit"+pic);cwd.mkdir()
        v=run(label+"-jit"+pic,[cli,"--native","run",script,"-I",folder],cwd,{"RYUPY_PIC":pic})
        actuals[mode,"jit"+pic]=v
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
    actuals[mode,"moved"]=v
    print("MOVED_EXACT",label,{k:v==oracles[k,mode] for k in pins},"loader",hash_bytes(raw),flush=True)
for mode in cases:
    native("native-"+mode,mode)
# Classification preserves raw CP-vs-native diagnostics, including explicit unsupported scopes.
expected_error_labels=["bad-date","bad-time","bad-zone","fake-date","fake-time","fake-zone","missing","unknown","duplicate","too-many"]
expected_metadata_ni=(1,b'',b'NotImplementedError: function lexical qualname is not available\n')
failures=[]
for mode in cases:
    for arm in ("jit0","jit1","moved"):
        v=actuals.get((mode,arm))
        if mode in ("values","callbacks","old_guards"):
            valid=v is not None and all(v==oracles[k,mode] for k in pins)
            kind="CP_EXACT_REQUIRED"
        elif mode=="errors":
            valid=v is not None and v[0]==0 and not v[2] and len(v[1].splitlines())==len(expected_error_labels) and all(line.startswith((label+" TypeError ").encode()) for line,label in zip(v[1].splitlines(),expected_error_labels))
            kind="TYPEERROR_CLASS_ONLY_NOT_CPYTHON_TEXT"
        elif mode=="old_subclasses":
            valid=v is not None and v[0]==1 and v[1]==b'' and hash_bytes(v[2])=="bf081563a34aa273e1d50a07db5b610cc2de071ef3e3f86583f4e77aa1e327a9"
            kind="EXISTING_UNSUPPORTED_SUBCLASS_BOUNDARY_REQUIRED"
        else:
            valid=v==expected_metadata_ni
            kind="EXISTING_PYFUNCTION_METADATA_NOT_CPYTHON"
        print("DATETIME_COMBINE_CLASSIFICATION",mode,arm,kind,valid,flush=True)
        if not valid:failures.append((mode,arm,kind))
assert not failures,failures
print("DATETIME_COMBINE_VALUE_CALL_SCOPE_COMPLETE_NOT_FULL_METADATA_OR_SUBCLASS",flush=True)
