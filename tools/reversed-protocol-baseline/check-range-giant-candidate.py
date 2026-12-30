"""Bounded execution of exact giant source on the independently safe lazy-range candidate only."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, signal, time
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
proof=work/"receipts";proof.mkdir()
giant=P(__file__).with_name("giant-cp-only.py").resolve()
fixture=giant.read_bytes()
assert hashlib.sha1(b"blob "+str(len(fixture)).encode()+bytes([0])+fixture).hexdigest()=="d336482d75c12bc164be8073285b7d591442f525"
print("EXACT_GIANT_SOURCE",hashlib.sha256(fixture).hexdigest(),"candidate only, baseline never run",flush=True)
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
failures=[]
native_results={}
range_blobs={"39":"d7076ac82467be2871996ece49537f7aec42a88a","312":"beb86b9623bdbc8db8bbc1855da72c2b0d2fbccc"}
# Poll actual owned child session/group RSS; a cap failure is red, never a privileged fallback.
RSS_CAP=1536*1024*1024
TIME_CAP=60.0
INTERVAL=0.01
PAGE=os.sysconf("SC_PAGE_SIZE")
def session_rss(sid):
    groups=set()
    rss=0
    procs=0
    for d in P("/proc").iterdir():
        if not d.name.isdecimal():continue
        try:
            # stat suffix is indexed from field 3 (state), session field 6, rss field 24.
            fields=(d/"stat").read_text().rsplit(")",1)[1].split()
            if int(fields[3])!=sid:continue
            groups.add(int(fields[2]))
            rss+=max(0,int(fields[21]))*PAGE
            procs+=1
        except (FileNotFoundError,ProcessLookupError,PermissionError,IndexError,ValueError):
            continue
    return rss,groups,procs
def run_capped(label,args,cwd,extra=None):
    env=dict(os.environ,PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH",None);env.pop("PYTHONHOME",None)
    env.update(extra or {})
    so=proof/(label+".stdout.raw")
    se=proof/(label+".stderr.raw")
    reason=None
    peak=0
    samples=0
    groups=set()
    with so.open("wb") as stdout,se.open("wb") as stderr:
        p=subprocess.Popen(list(map(str,args)),cwd=cwd,env=env,stdout=stdout,stderr=stderr,start_new_session=True)
        sid=p.pid
        start=time.monotonic()
        try:
            while True:
                rss,live_groups,procs=session_rss(sid)
                peak=max(peak,rss);samples+=1;groups.update(live_groups)
                if rss>RSS_CAP:
                    reason="rss-cap"
                    break
                if time.monotonic()-start>TIME_CAP:
                    reason="time-cap"
                    break
                if p.poll() is not None and not procs:
                    break
                time.sleep(INTERVAL)
        finally:
            if reason is not None or p.poll() is None:
                # Re-snapshot only this isolated owned session; never signal unrelated processes.
                _,live_groups,_=session_rss(sid)
                if p.poll() is None:live_groups.add(sid)
                for group in live_groups:
                    try:os.killpg(group,signal.SIGKILL)
                    except ProcessLookupError:pass
            p.wait(timeout=5)
    out,err=so.read_bytes(),se.read_bytes()
    if sid not in groups and reason is None: reason="watchdog-unobserved"
    receipt=dict(label=label,session=sid,observed_groups=sorted(groups),cap_rss_bytes=RSS_CAP,cap_seconds=TIME_CAP,poll_seconds=INTERVAL,peak_sampled_group_rss_bytes=peak,samples=samples,cap_trigger=reason,exit=p.returncode)
    (proof/(label+".watchdog.json")).write_text(json.dumps(receipt)+"\n")
    print("WATCHDOG_RECEIPT",json.dumps(receipt),flush=True)
    print("RAW",label,p.returncode,repr(out),repr(err),hash_bytes(out),hash_bytes(err),flush=True)
    if reason is not None:
        failures.append((label,reason))
        raise AssertionError(("owned process watchdog blocked",label,reason,p.returncode))
    return p.returncode,out,err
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
    result=run_capped("cp"+k+"-giant",[py,"-IBS",giant],work)
    assert result[0]==0 and not result[2] and hash_bytes(result[1])=="6f13235c1d511d51edd68f2e0ec3d5dc3b4acb8c07fcbb167a3963b68c38121d",result
    oracles[k,"giant"]=result
def assess(mode,label,v):
    native_results[mode,label]=v
    ok=all(v==oracles[k,mode] for k in pins)
    print("GIANT_CANDIDATE_EXACT",label,ok,flush=True)
    if not ok:failures.append((mode,label))
def native(label,mode):
    assert mode=="giant" and label=="native-candidate-giant"
    folder=work/label;folder.mkdir()
    script=folder/"entry.py";script.write_bytes(fixture)
    print("SOURCE", label,hash_bytes(script.read_bytes()),"no source override",flush=True)
    for pic in ("0","1"):
        # Separate cwd for fixtures written at runtime.
        cwd=work/(label+"-jit"+pic);cwd.mkdir()
        v=run_capped(label+"-jit"+pic,[cli,"--native","run",script,"-I",folder],cwd,{"RYUPY_PIC":pic})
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
        raise AssertionError(("unexpected AOT rejection",a))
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
    v=run_capped(label+"-moved",[moved/"entry"],cwd,{"PATH":"","PYTHONHOME":"/absent","PYTHONPATH":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(loader)})
    files=list(work.glob(loader.name+".*"));assert len(files)==1
    raw=b"".join(f.read_bytes() for f in files)
    assert b"transferring control" in raw and all(x not in raw.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython"))
    (proof/(label+"-loader.raw")).write_bytes(raw)
    print("MOVED_EXACT",label,{k:v==oracles[k,mode] for k in pins},"loader",hash_bytes(raw),flush=True)
    assess(mode,"moved",v)
native("native-candidate-giant","giant")
assert set(native_results)=={("giant",m) for m in ("jit0","jit1","moved")}
print("GIANT_SAFE_FAILURES",failures,flush=True)
assert not failures,failures
print("GIANT_SAFE_CANDIDATE_COMPLETE",flush=True)
