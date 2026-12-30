"""Strict sys.getdefaultencoding baseline; no product changes or source override."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
fixture=P(__file__).with_name("case.py").read_text()
cli=root/"target/release/ryupy"
pins={"39":("3.9.25","67df01699c8d89982172854fd996ba83da084b2c"),
"312":("3.12.13","6ed28ec5fbd8bab6201abe1bb6d6c544da97e54f")}
locales={"utf8":{"LC_ALL":"C.UTF-8","LANG":"C.UTF-8","PYTHONUTF8":"1","PYTHONCOERCECLOCALE":"0"},
"C":{"LC_ALL":"C","LANG":"C","PYTHONUTF8":"0","PYTHONCOERCECLOCALE":"0"}}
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
assert set(cases)=={"values","metadata","errors","old_guards","old_metadata"},cases.keys()
probe="""import sys,locale,json
print(json.dumps(dict(version=sys.version.split()[0],origin=sys.__spec__.origin,utf8_mode=sys.flags.utf8_mode,active_ctype=locale.setlocale(locale.LC_CTYPE,None),default=sys.getdefaultencoding())))
"""
for k,(ver,source_blob) in pins.items():
    py=work/("cp"+k)/"bin/python"
    for loc,settings in locales.items():
        rc,out,err=run("cp"+k+"-"+loc+"-provenance",[py,"-BS","-X","utf8="+settings["PYTHONUTF8"],"-c",probe],work,settings)
        record=json.loads(out)
        assert rc==0 and not err and record["version"]==ver and record["origin"]=="built-in" and record["default"]=="utf-8" and record["utf8_mode"]==int(settings["PYTHONUTF8"]) and record["active_ctype"]==settings["LC_ALL"],record
        print("CP_SYS_SOURCE_LOCK",k,source_blob,flush=True)
        for name,code in cases.items():
            if loc=="C" and name!="values":continue
            folder=work/("cp"+k+"-"+loc+"-"+name);folder.mkdir()
            script=folder/"entry.py";script.write_text(code)
            v=run("cp"+k+"-"+loc+"-"+name,[py,"-BS",script],folder,settings)
            assert v[0]==0,(name,v)
            oracles[k,loc,name]=v
for name in cases:
    print("CP_VERSION_EQUAL",name,oracles["39","utf8",name]==oracles["312","utf8",name],flush=True)
for k in pins:
    assert oracles[k,"C","values"]==oracles[k,"utf8","values"]
failures=[]
def checked(label,loc,mode,v):
    if mode in ("values","old_guards"):
        good=all(v==oracles[k,loc,mode] for k in pins)
        classification="dual CP exact"
    elif mode in ("metadata","old_metadata"):
        good=v==(1,b"",b"NotImplementedError: function lexical qualname is not available\n")
        classification="existing PyFunction metadata boundary, not CP compatible"
    elif mode=="errors":
        expect=b"positional TypeError getdefaultencoding() takes 0 positional arguments but 1 were given\nkeyword TypeError getdefaultencoding() got an unexpected keyword argument 'encoding'\ntwo TypeError getdefaultencoding() takes 0 positional arguments but 2 were given\n"
        good=v==(0,expect,b"")
        classification="TypeError semantics, native binder raw differs from CP"
    else:raise AssertionError(mode)
    print("SYS_SCOPE_GATE",label,loc,mode,good,classification,flush=True)
    if not good:failures.append(label+"-"+loc)
def native(label,mode):
    folder=work/label;folder.mkdir()
    script=folder/"entry.py";script.write_text(cases[mode])
    print("SOURCE", label,hash_bytes(script.read_bytes()),"no source override",flush=True)
    for loc,settings in locales.items():
        if loc=="C" and mode!="values":continue
        for pic in ("0","1"):
            cwd=work/(label+"-"+loc+"-jit"+pic);cwd.mkdir()
            v=run(label+"-"+loc+"-jit"+pic,[cli,"--native","run",script,"-I",folder],cwd,dict(settings,RYUPY_PIC=pic))
            print("JIT_EXACT",label,loc,pic,{k:v==oracles[k,loc,mode] for k in pins},flush=True)
            checked(label+"-jit"+pic,loc,mode,v)
    out=work/(label+"-build")
    cwd=work/(label+"-buildcwd");cwd.mkdir()
    a=run(label+"-build",[cli,"--native",script,"--mode","standalone","-I",folder,"-o",out],cwd,timeout=1200)
    receipts={k:[str(p.relative_to(out)) for p in out.rglob(pattern)] for k,pattern in (("ilc","*.ilc.rsp"),("pe","*.dll"),("host","Host.csproj"),("exe","entry.dist/entry"))}
    print("AOT_PHYSICAL",label,json.dumps(receipts),flush=True)
    dist=out/"entry.dist"
    if a[0]!=0:
        assert not (dist/"entry").exists()
        print("AOT_REJECTED",label,"NO_PE_ILC",not receipts["ilc"] and not receipts["pe"],flush=True);failures.append(label+"-build");return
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
    for loc,settings in locales.items():
        if loc=="C" and mode!="values":continue
        cwd=work/(label+"-movedcwd-"+loc);cwd.mkdir()
        loader=work/(label+"-loader-"+loc)
        v=run(label+"-moved-"+loc,[moved/"entry"],cwd,dict(settings,PATH="",PYTHONHOME="/absent",PYTHONPATH="/absent",DOTNET_ROOT="/absent",LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(loader)))
        files=list(work.glob(loader.name+".*"));assert files
        raw=b"".join(f.read_bytes() for f in files)
        assert b"transferring control" in raw and all(x not in raw.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython"))
        print("MOVED_EXACT",label,loc,{k:v==oracles[k,loc,mode] for k in pins},"loader",hash_bytes(raw),flush=True)
        checked(label+"-moved",loc,mode,v)
for mode in cases:
    native("native-"+mode,mode)
assert not failures,failures
print("SYS_DEFAULT_ENCODING_SCOPED_GATES_PASSED_NOT_FULL_METADATA",flush=True)
