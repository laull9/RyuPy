"""Strict replay of original nine and supplemental eight reversed protocol fixtures."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
fixtures=[P(__file__).with_name(name).read_text() for name in ("case.py","supplement.py")]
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
cases={}
for fixture in fixtures:
    for name,body in re.findall(r'^(?:if|elif) CASE == "([^"]+)":\n(.*?)(?=^elif CASE|\Z)',fixture,re.M|re.S):
        cases[name]=textwrap.dedent(body)
assert set(cases)=={"ordinary_protocol","ordinary_errors","list_live","explicit_hooks","old_list_subclass","old_native","element_live","nonsequence","metadata","shadow","getattribute","descriptor","rebind","slot_errors","reentrant","native_ancestor","list_identity"},cases.keys()
probe="""import sys,builtins,pathlib,hashlib,json,xml.etree.ElementTree as et,_elementtree
p=pathlib.Path(et.__file__);b=p.read_bytes()
print(json.dumps(dict(version=sys.version.split()[0],source=str(p),origin=et.__spec__.origin,blob=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest(),sha256=hashlib.sha256(b).hexdigest(),canonical_reversed=reversed is builtins.reversed and reversed.__module__=="builtins" and reversed.__name__=="reversed",actual_c_builtin=et.Element is _elementtree.Element,c_origin=_elementtree.__spec__.origin)))
"""
for k,(ver,blob,c_blob,list_blob) in pins.items():
    py=work/("cp"+k)/"bin/python"
    rc,out,err=run("cp"+k+"-provenance",[py,"-IBS","-c",probe],work)
    rec=json.loads(out)
    assert rc==0 and not err and rec["version"]==ver and rec["blob"]==blob and rec["canonical_reversed"] and rec["actual_c_builtin"] and rec["c_origin"] not in (None,"frozen"),rec
    print("CP_REVERSED_SOURCE_LOCK",k,blob,c_blob,list_blob,flush=True)
    for name,code in cases.items():
        folder=work/("cp"+k+"-"+name);folder.mkdir()
        script=folder/"entry.py";script.write_text(code)
        v=run("cp"+k+"-"+name,[py,"-IBS",script],folder)
        assert v[0]==0 and v[2]==b"",v
        oracles[k,name]=v
        shutil.rmtree(folder)
for name in cases:print("CP_VERSION_EQUAL",name,oracles["39",name]==oracles["312",name],flush=True)
failures=[]
held={"element_live":"9c0dacb2bd6af6abfbe23e32b5c1f0b80f3fa0495b7f6af969cdc9d78ed1771a","nonsequence":"66885557d7f17ba14e7b6c0c849289bbfacbe553366062df4d8492b250446e73"}
def check(mode,v):
    rc,out,err=v
    cp=oracles["312",mode]
    if mode=="getattribute":
        return rc!=0 and b"E0100" in err and b"__getattribute__" in err
    if rc or err:return False
    if mode in held:return hash_bytes(out)==held[mode]
    if mode=="native_ancestor":
        return out==cp[1].replace(b"native-ancestor 11 10",b"native-ancestor 41 40")
    if mode=="list_identity":
        return out==cp[1].replace(b"list_reverseiterator",b"ReverseIterator")
    if mode=="metadata":
        # Authentic existing root type, not full CPython iterator metadata.
        lines=out.splitlines()
        return len(lines)==12 and lines[0]==b"list type ReverseIterator True" and all(
            label in lines[2*i] for i,label in enumerate([b"list",b"tuple",b"range",b"text",b"bytes",b"element"]))
    if mode in ("ordinary_errors","slot_errors"):
        # Error classes/ordering must match; existing canonical binder text can differ.
        def shape(b):
            return [re.sub(rb"((?:length-error|construct-error|read-error) (?:TypeError|ValueError)) .*",rb"\1",line) for line in b.splitlines()]
        return shape(out)==shape(cp[1])
    return all(v==oracles[k,mode] for k in pins)
def assess(mode,label,v):
    ok=check(mode,v)
    print("SCOPED_CHECK",mode,label,ok,flush=True)
    if not ok:failures.append((mode,label))
def native(label,mode):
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
        if mode!="getattribute" or not check(mode,a) or any(receipts.values()):failures.append((mode,"aot-static"))
        return
    if mode=="getattribute":failures.append((mode,"unexpected-aot"))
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
print("REVERSED_SCOPED_FAILURES",failures,flush=True)
assert not failures,failures
print("REVERSED_SCOPED_COMPLETE",flush=True)
