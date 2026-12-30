"""Safe bounded range cursor candidate, preserving old failures and never executing giant native cases."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
fixtures=[P(__file__).with_name(name).read_text() for name in ("case.py","supplement.py","range-case.py")]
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
cases["prefix-only"]=P(__file__).with_name("range-prefix-only.py").read_text()
selected={"finite","prefix","prefix-only","errors","range_metadata","ordinary_protocol","list_live","explicit_hooks","old_native","element_live","nonsequence","metadata","list_identity"}
assert selected <= set(cases)
cases={k:v for k,v in cases.items() if k in selected}
# No giant source can enter a native mode, including the physical build.
giant=P(__file__).with_name("giant-cp-only.py").resolve()
assert giant.is_file()
print("GIANT_CP_ONLY",hash_bytes(giant.read_bytes()),"native source never created nor executed",flush=True)
range_blobs={"39":"d7076ac82467be2871996ece49537f7aec42a88a","312":"beb86b9623bdbc8db8bbc1855da72c2b0d2fbccc"}

probe="""import sys,builtins,pathlib,hashlib,json,xml.etree.ElementTree as et,_elementtree
p=pathlib.Path(et.__file__);b=p.read_bytes()
print(json.dumps(dict(version=sys.version.split()[0],source=str(p),origin=et.__spec__.origin,blob=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest(),sha256=hashlib.sha256(b).hexdigest(),canonical_reversed=reversed is builtins.reversed and reversed.__module__=="builtins" and reversed.__name__=="reversed",actual_c_builtin=et.Element is _elementtree.Element,c_origin=_elementtree.__spec__.origin)))
"""
for k,(ver,blob,c_blob,list_blob) in pins.items():
    py=work/("cp"+k)/"bin/python"
    rc,out,err=run("cp"+k+"-provenance",[py,"-IBS","-c",probe],work)
    rec=json.loads(out)
    assert rc==0 and not err and rec["version"]==ver and rec["blob"]==blob and rec["canonical_reversed"] and rec["actual_c_builtin"] and rec["c_origin"] not in (None,"frozen"),rec
    print("CP_REVERSED_SOURCE_LOCK",k,blob,c_blob,list_blob,range_blobs[k],flush=True)
    g=run("cp"+k+"-giant-cp-only",[py,"-IBS",giant],work,timeout=10)
    assert g[0]==0 and not g[2],g
    oracles[k,"giant-cp-only"]=g
    print("SKIP_NATIVE_HUGE",k,"9**9 and >long.MaxValue spans",flush=True)
    for name,code in cases.items():
        folder=work/("cp"+k+"-"+name);folder.mkdir()
        script=folder/"entry.py";script.write_text(code)
        v=run("cp"+k+"-"+name,[py,"-IBS",script],folder)
        assert v[0]==0 and v[2]==b"",v
        oracles[k,name]=v
        shutil.rmtree(folder)
for name in cases:print("CP_VERSION_EQUAL",name,oracles["39",name]==oracles["312",name],flush=True)
# Native constructor/subscript/metadata limitations are separate old receipts; only exact range cursor changes.
held={"element_live":"9c0dacb2bd6af6abfbe23e32b5c1f0b80f3fa0495b7f6af969cdc9d78ed1771a","nonsequence":"66885557d7f17ba14e7b6c0c849289bbfacbe553366062df4d8492b250446e73","errors":"8c35c95124590c2b6931907cb2489ab16e7ece88a7948b906e1275574944db8f"}
native_results={}
failures=[]
def check(mode,v):
    rc,out,err=v
    cp=oracles["312",mode]
    if mode=="prefix":
        # Original negative receipt 52810329132: rc1, stdout b2c3bb47...,
        # stderr31bdac84... TypeError range not subscriptable, preserved upstream.
        # Only accepted sealed range[0] repair 52816247355 changes this receipt.
        print("AUTHORIZED_PREFIX_DELTA_FROM_52810329132", 1,
              "b2c3bb47c3de95ef23fcf58dad9fe6e47ba0759bb0f5c1dbb1893d953e478e02",
              "31bdac8458ebc8f6f274a61eb84af8fecb5985c4e12a3d72debec904303566f7",
              "to accepted 52816247355 exact CP both sizes", flush=True)
        return rc==0 and not err and hash_bytes(out)=="20ea02bf460bb6519df92a5b5afd6938ea88c1f1f5a86bcedbb312ce017754e1" and all(v==oracles[k,mode] for k in pins)
    if rc or err:return False
    if mode in held:return hash_bytes(out)==held[mode]
    if mode=="list_identity":return out==cp[1].replace(b"list_reverseiterator",b"ReverseIterator")
    if mode=="range_metadata":
        # Restore only the actual cursor CLR name when comparing old held metadata.
        return hash_bytes(out.replace(b"RangeReverseIterator",b"PyReversedIter"))=="22a48de701ab4d51678c85a4ebef3da9206bce2f3b237035379e84969213e646" and b"reverse RangeReverseIterator True False" in out
    if mode=="metadata":
        lines=out.splitlines()
        if len(lines)!=12 or lines[4]!=b"range type RangeReverseIterator True":return False
        lines[4]=lines[4].replace(b"RangeReverseIterator",b"PyReversedIter")
        lines[5]=lines[5].replace(b"RangeReverseIterator",b"PyReversedIter")
        return hash_bytes(b"\n".join(lines)+b"\n")=="c3e12a4989780c24498ca9077b3e4a46794eb4ab88a3b3a6c18a8b05e4beafe0"
    return all(v==oracles[k,mode] for k in pins)
def assess(mode,label,v):
    native_results[mode,label]=v
    ok=check(mode,v)
    print("SAFE_RANGE_SCOPED",mode,label,ok,"CP_EXACT",v==oracles["312",mode],flush=True)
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
        failures.append((mode,"unexpected-aot-rejection"))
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
assert not any("giant" in key[0] for key in native_results)
for k in selected:
    assert all((k,m) in native_results for m in ("jit0","jit1","moved")),k
assert oracles["39","giant-cp-only"]==oracles["312","giant-cp-only"]
print("SAFE_RANGE_SCOPED_FAILURES",failures,flush=True)
assert not failures,failures
print("RANGE_REVERSE_SAFE_SCOPED_COMPLETE",flush=True)
