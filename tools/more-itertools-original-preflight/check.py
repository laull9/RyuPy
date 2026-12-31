"""Read-only upstream original unittest + native import preflight; no package execution beyond import."""
import hashlib, json, os, pathlib, shutil, subprocess, signal, time, re
P=pathlib.Path
root=P.cwd()
work=P(os.environ["WORKROOT"])
upstream=P(os.environ["UPSTREAM_ROOT"])
proof=work/"receipts";proof.mkdir()
pins=json.loads(P(__file__).with_name("pins.json").read_bytes())
cli=root/"target/release/ryupy"
failures=[]
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+bytes([0])+b).hexdigest()
def git(folder,*args):return subprocess.check_output(["git","-C",str(folder),*args],text=True).strip()
def check_tree(folder,commit,tree,paths):
    assert git(folder,"rev-parse","HEAD")==commit
    assert git(folder,"rev-parse","HEAD^{tree}")==tree
    assert not git(folder,"status","--porcelain","--untracked-files=no")
    for name,sha in paths.items():
        assert blob((folder/name).read_bytes())==sha,(name,sha)
        print("PIN",name,sha,flush=True)
check_tree(root,pins["product"],pins["product_tree"],pins["product_paths"])
check_tree(upstream,pins["upstream"],pins["upstream_tree"],pins["upstream_paths"])
assert set(str(p.relative_to(upstream)) for p in (upstream/"more_itertools").rglob("*") if p.is_file())=={p for p in pins["upstream_paths"] if p.startswith("more_itertools/")}
print("EXACT_PRODUCT",pins["product"],pins["product_tree"],"CLI_SHA256",hash_bytes(cli.read_bytes()),flush=True)
print("EXACT_UPSTREAM",pins["upstream"],pins["upstream_tree"],"MIT LICENSE",pins["upstream_paths"]["LICENSE"],flush=True)
print("ORIGINAL_TEST","tests.test_more.RlocateTests.test_efficient_reversal", "range length",9**9,"target",9**9-2, "original source unchanged, no test copy",flush=True)
def clean_env(extra=None):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0")
    env.update(extra or {})
    return env
def run(label,args,cwd,extra=None,timeout=240):
    p=subprocess.run(list(map(str,args)),cwd=cwd,env=clean_env(extra),capture_output=True,timeout=timeout)
    for name,value in (("stdout",p.stdout),("stderr",p.stderr),("status",(str(p.returncode)+"\n").encode())):
        (proof/(label+"."+name+".raw")).write_bytes(value)
    print("RAW",label,p.returncode,repr(p.stdout),repr(p.stderr),len(p.stdout),len(p.stderr),hash_bytes(p.stdout),hash_bytes(p.stderr),flush=True)
    return p.returncode,p.stdout,p.stderr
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
    env=clean_env(extra)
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

probe = """import sys,json,pathlib,hashlib,more_itertools as mi,tests.test_more as original
paths=[pathlib.Path(mi.__file__).resolve(),pathlib.Path(original.__file__).resolve()]
def blob(p):
    b=p.read_bytes()
    return hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest()
print(json.dumps(dict(version=sys.version.split()[0],implementation=sys.implementation.name,package_version=mi.__version__,package=str(paths[0]),test=str(paths[1]),blobs=[blob(p) for p in paths])))
"""
for arm,version in (("39","3.9.25"),("312","3.12.13")):
    py=work/("cp"+arm)/"bin/python"
    rc,out,err=run("cp"+arm+"-provenance",[py,"-BS","-c",probe],upstream)
    expected={"version":version,"implementation":"cpython","package_version":"10.7.0","package":str(upstream/"more_itertools/__init__.py"),"test":str(upstream/"tests/test_more.py"),"blobs":[pins["upstream_paths"]["more_itertools/__init__.py"],pins["upstream_paths"]["tests/test_more.py"]]}
    assert rc==0 and not err and json.loads(out)==expected,(rc,out,err)
    # Original documented unittest command targets actual unchanged class/method.
    result=run_capped("cp"+arm+"-original-test",[py,"-BS","-m","unittest","-v","tests.test_more.RlocateTests.test_efficient_reversal"],upstream)
    (proof/("cp"+arm+"-original-test.status.raw")).write_text(str(result[0])+"\n")
    assert result[0]==0 and not result[1] and b"test_efficient_reversal" in result[2] and b"RlocateTests" in result[2] and b"... ok" in result[2] and re.search(rb"Ran 1 test in [0-9.]+s\n\nOK\n",result[2]),result
    check_tree(upstream,pins["upstream"],pins["upstream_tree"],pins["upstream_paths"])
# Exact upstream package tree, not a source rewrite or module adapter.
folder=work/"native-original-import"
folder.mkdir()
shutil.copytree(upstream/"more_itertools",folder/"more_itertools")
for path,sha in pins["upstream_paths"].items():
    if path.startswith("more_itertools/"): assert blob((folder/path).read_bytes())==sha
entry=folder/"entry.py"
entry.write_text('import more_itertools as mi\nprint("MORE_IMPORT_PREFLIGHT_OK")\n')
print("PREFLIGHT_ENTRY",blob(entry.read_bytes()),hash_bytes(entry.read_bytes()),flush=True)
def classify(result):
    rc,out,err=result
    if result==(0,b"MORE_IMPORT_PREFLIGHT_OK\n",b""):return "import-only-preflight-success-not-project-success"
    if rc!=0 and not out and re.search(rb"\bE(?:0002|0100)\b",err):return "static-first-wall"
    if rc!=0 and not out and re.search(rb"(?:ImportError|ModuleNotFoundError)",err):return "native-import-first-wall"
    if rc!=0 and not out and b"Traceback" in err:return "native-import-execution-first-wall"
    return "unexpected-result"
observed={}
for pic in ("0","1"):
    cwd=work/("native-jit"+pic);cwd.mkdir()
    result=run("native-jit"+pic,[cli,"--native","run",entry,"-I",folder],cwd,{"RYUPY_PIC":pic})
    observed["jit"+pic]=classify(result)
    print("IMPORT_PREFLIGHT","jit"+pic,observed["jit"+pic],flush=True)
    assert observed["jit"+pic]!="unexpected-result",result
# No native original test run even if import succeeds; each native arm executes import only.
cwd=work/"native-buildcwd";cwd.mkdir()
out=work/"native-build"
a=run("native-build",[cli,"--native",entry,"--mode","standalone","-I",folder,"-o",out],cwd,timeout=1200)
receipts={k:[str(p.relative_to(out)) for p in out.rglob(pattern)] for k,pattern in (("ilc","*.ilc.rsp"),("pe","*.dll"),("host","Host.csproj"),("exe","entry.dist/entry"))}
print("AOT_PHYSICAL",json.dumps(receipts),flush=True)
dist=out/"entry.dist"
if a[0]!=0:
    observed["aot"]=classify(a)
    assert observed["aot"]=="static-first-wall" and not any(receipts.values()),(a,receipts)
    print("AOT_REJECTED","no_PE_ILC_launcher",True,flush=True)
else:
    exe=dist/"entry"
    assert exe.is_file() and exe.read_bytes()[:4]==bytes([127,69,76,70])
    assert receipts["ilc"] and receipts["pe"] and receipts["host"]
    rsp,=list(out.rglob("*.ilc.rsp"))
    text=rsp.read_text(encoding="utf-8-sig")
    assert "RyuPy.Runtime.dll" in text and "entry.dll" in text and "RyuPy.CPython.dll" not in text and "libpython" not in text.lower()
    pe=next(p for p in out.rglob("entry.dll") if p.parent.name.startswith("attempt-"))
    assert pe.read_bytes()[:2]==b"MZ"
    print("PE_ILC_ELF_HASH",hash_bytes(pe.read_bytes()),hash_bytes(rsp.read_bytes()),hash_bytes(exe.read_bytes()),flush=True)
    assert not any(p.suffix in (".py",".pyc") or "libpython" in p.name.lower() or p.name in ("cpython-provider.json","ryupy-cpython.json") for p in dist.rglob("*"))
    moved=work/"native moved";shutil.move(dist,moved)
    # CI-owned checkout and copied source tree removed before relocated entry.
    shutil.rmtree(folder);shutil.rmtree(out);shutil.rmtree(upstream)
    assert not folder.exists() and not out.exists() and not upstream.exists()
    cwd=work/"native-movedcwd";cwd.mkdir()
    loader=work/"native-loader"
    result=run("native-moved",[moved/"entry"],cwd,{"PATH":"","PYTHONHOME":"/absent","PYTHONPATH":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(loader)})
    files=list(work.glob(loader.name+".*"));assert len(files)==1
    raw=files[0].read_bytes()
    assert b"transferring control" in raw and all(x not in raw.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython"))
    (proof/"native-loader.raw").write_bytes(raw)
    print("MOVED_SOURCE_FREE",hash_bytes(raw),flush=True)
    observed["aot"]=classify(result)
    assert observed["aot"]!="unexpected-result",result
print("IMPORT_PREFLIGHT_SUMMARY",json.dumps(observed,sort_keys=True),flush=True)
assert not failures,failures
(proof/"summary.json").write_text(json.dumps({"product":pins["product"],"tree":pins["product_tree"],"upstream":pins["upstream"],"upstream_tree":pins["upstream_tree"],"cp_original_test":"both passed","native_observed":observed,"native_original_test_executed":False,"project_compatibility_claimed":False,"performance_claim":False,"fixed20_changed":False},indent=2)+"\n")
print("MORE_ITERTOOLS_ORIGINAL_CP_AND_NATIVE_IMPORT_PREFLIGHT_ONLY",flush=True)
