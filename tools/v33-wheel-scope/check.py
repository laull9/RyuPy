"""Minimal v33 cross: existing wheel/owner domains remain independent of new publisher tickets."""
import hashlib,json,os,runpy,shutil,subprocess,sys,tempfile
from pathlib import Path
CARRIER=Path(__file__).resolve().parents[2]
ROOT=Path.cwd().resolve()
sys.path.insert(0,str(ROOT/"tests/validation/hybrid_native_owner_demand"))
from hard_pe import registrations,callarg

# Original locked wheel and real ILC/loader/inventory helpers, unchanged bytes.
source=CARRIER/"tools/wheel-byte-data-boundary-physical24/check.py"
text=source.read_text()
mark="# Original two cases share one actual installed root"
assert text.count(mark)==1
W={"__file__":str(source),"__name__":"exact_wheel_helpers"}
exec(compile(text[:text.index(mark)],str(source),"exec"),W)
cli=W["cli"];work=Path(os.environ["WORKROOT"])
reader=Path(os.environ["ACTUAL_PE"])
cpbins=W["cpbins"]
flag="--experimental-native-star-receiver"
cases=runpy.run_path(str(ROOT/"tests/validation/hybrid_native_owner_demand/check.py"))["CASES"]
orig=runpy.run_path(str(ROOT/"tests/validation/hybrid_native_receiver/check.py"))["CASES"]["ordered_star"]["files"]

def write_graph(src,files):
    for name,body in files.items():
        p=src/name;p.parent.mkdir(exist_ok=True,parents=True)
        p.write_bytes(body if isinstance(body,bytes) else body.encode())
def verify_sources(src,files):
    assert all((src/n).read_bytes()==(b if isinstance(b,bytes) else b.encode()) for n,b in files.items())
def setup(label):
    case=work/label;case.mkdir();src=case/"src";src.mkdir()
    version,filename,digest,blake,anchor,files=W["WHEELS"]["tzdata"]
    wheel=W["get_archive"](src,"tzdata",version,filename,digest,blake)
    archive=W["verify_archive"](wheel,digest);site=src/"installed";W["install_same_root"](site,wheel)
    W["select_data"](site,archive,anchor,files)
    request=W["write_request"](src/"wheel.json",wheel,archive,anchor,files)
    return case,src,site,anchor,files,archive,request
def bare(label):
    case=work/label;case.mkdir();src=case/"src";src.mkdir();return case,src
def cp_ref(src,entry,paths=()):
    result=[]
    for tag,p in cpbins.items():
        with tempfile.TemporaryDirectory(dir=src.parent) as tmp:
            cwd=Path(tmp);env=W["clean"](cwd/"home",cwd/"tmp")
            if paths:env["PYTHONPATH"]=os.pathsep.join(map(str,paths))
            result.append(W["invoke"]([p,"-SB",entry],cwd,env,180))
    assert W["eq"](*result) and result[0].returncode==0 and not result[0].stderr,result
    print("V33_DUAL_CP",src.parent.name,W["receipt"](result[0]),flush=True);return result[0]
def absent(out):
    assert not list(out.rglob("*.dll")) and not list(out.rglob("*.ilc.rsp")) and not (out/"entry.dist/entry").exists() and not (out/"entry.onefile/entry").exists()
def pe_data(out):
    pe,=[f for f in (out/"entry.build").rglob("entry.dll") if f.parent.name.startswith("attempt-")]
    d=json.loads(subprocess.check_output(["dotnet",reader,pe],cwd=out))
    print("V33_ACTUAL_PE",out.parent.name,W["sha"](pe),flush=True)
    return d
def no_receiver(d):
    assert not any(callarg(i,n,"PyModuleInstances") for m in d["Methods"] for i in m["IL"]
                   for n in ("BindReceiverStarSite","ImportReceiverStar","CallDirectGlobals"))
    assert not any(callarg(i,"RegisterInstanceSourceLocated") for m in d["Methods"] for i in m["IL"])
def wheel_arm(label,files,expected_old=False,ordering=False):
    case,src,site,anchor,selected,archive,request=setup(label)
    write_graph(src,files);entry=src/"entry.py";cp=cp_ref(src,entry,[site])
    if ordering:
        errors=[]
        for name,before in (("receiver-before-wheel",True),("receiver-after-wheel",False)):
            out=src/name;cmd=W["wheel_cli"](entry,site,anchor,request,out)
            i=cmd.index("--wheel-resources");cmd.insert(i if before else i+2,flag)
            r=W["invoke"](cmd,src,W["env"],300)
            print("V33_ACTUAL_CLI_WHEEL_RECEIVER_INTERSECTION",name,W["receipt"](r),flush=True)
            assert r.returncode==1 and not r.stdout and "--wheel-resources 不接受provider/额外数据或实验性来源权限".encode() in r.stderr
            absent(out);errors.append(r.stderr)
        assert errors[0]==errors[1]
    out=src/"positive";r=W["invoke"](W["wheel_cli"](entry,site,anchor,request,out),src,W["env"],1200)
    print("V33_WHEEL_BUILD",label,W["receipt"](r),flush=True);assert r.returncode==0
    dist,m,inventory,rsp=W["verify_aot"](out,"entry")
    W["verify_wheel_manifest"](dist,m,inventory,archive,site,anchor,selected)
    data=pe_data(out);regs,seals,_=registrations(data)
    assert not seals and {n for n,v in regs.items() if v["kind"]==2}=={"tzdata","tzdata.zoneinfo"}
    assert {loc["module_name"] for loc in m["module_locations"]}=={"tzdata","tzdata.zoneinfo"}
    no_receiver(data)
    assert not any(callarg(i,a) for x in data["Methods"] for i in x["IL"] for a in ("PrepareHardNamedFromList","PrepareHardRelativeFromList","ReadHardNamedFromList","OpenDeletionFlowStar","ImportDeletionFlowStar","RecordDeletionFlowStar"))
    dest=case/"moved";shutil.move(dist,dest)
    assert W["strict_inventory"](dest,"entry")== (m,inventory)
    verify_sources(src,files);shutil.rmtree(src);assert not src.exists()
    p,ld=W["run_direct"](dest/"entry",case/"run",case/"tmp",case/"ld")
    assert W["strict_inventory"](dest,"entry")== (m,inventory)
    print("V33_WHEEL_MOVED",label,W["receipt"](p),ld,flush=True)
    if expected_old:
        assert cp.stdout.count(b"named new 5\n")==1 and (p.returncode,p.stdout,p.stderr)==(0,cp.stdout.replace(b"named new 5\n",b"named old 5\n"),b"")
        assert W["H"](p.stdout)=="8f05fdd45c299b50f0fec417b5c1be9bdaba8222da32f6197a0983047f7e666f"
        print("V33_OLD_NAMED_BOUNDARY_NOT_CP",flush=True)
    else:
        assert W["eq"](p,cp)
        assert W["H"](p.stdout)=="cdc86cf81f3fe63fac3c8940749c6caafed75732c8b04752858727c6c9f049d1"
        print("V33_PURE_WHEEL_CP_EQUAL",flush=True)

wheel_arm("independent_wheel",{"entry.py":W["TZ_ENTRY"]},ordering=True)
# Exact v32 known named fallback graph, not a CP support claim.
wheel_arm("named_old_wheel",{"lake/__init__.py":"first='old'\n","lake/child.py":"import lake\nlake.first='new'\nx=5\n","entry.py":"\nfrom lake import first,child\nprint('named',first,child.x)\n"+W["TZ_ENTRY"]},expected_old=True)

# Actual old entry cached dictionary control with default owner selection.
case,src=bare("old_entry_cache")
body=(ROOT/"tests/e2e/phase3/m3_13_ordinary_mi_cached_entry.py").read_bytes()
files={"entry.py":body};write_graph(src,files);entry=src/"entry.py";cp=cp_ref(src,entry)
jit=W["invoke"]([cli,"--native","run",entry],src,W["env"],300)
print("V33_OLD_CACHE_JIT",W["receipt"](jit),flush=True);assert W["eq"](jit,cp)
out=src/"cache-publication"
r=W["invoke"]([cli,"--native",entry,"--mode","standalone","-o",out],src,W["env"],1200)
print("V33_OLD_CACHE_BUILD",W["receipt"](r),flush=True);assert r.returncode==0
dist,m,inventory,rsp=W["verify_aot"](out,"entry");data=pe_data(out);no_receiver(data)
regs,seals,_=registrations(data);assert "__main__" in regs and not seals
live=[(x["Name"],x["IL"][j-1]["Arg"]) for x in data["Methods"] for j,i in enumerate(x["IL"])
      if j and callarg(i,"PrepareSiblingClass","PyOps") and x["IL"][j-1]["Op"]=="ldstr" and str(x["IL"][j-1]["Arg"]).startswith("@linked:@live:")]
wanted={(regs["__main__"]["init"],"@linked:@live:__main__#"+s) for s in ("Root","Left,__main__#Root","Right,__main__#Root","Join,__main__#Left,__main__#Right")}
assert set(live)==wanted and len(live)==len(wanted),live
desc=[x["Name"] for x in data["Methods"] for i in x["IL"] if callarg(i,"CaptureLinkedDescriptor","PyOps")]
assert desc==[regs["__main__"]["init"]],desc
dest=case/"moved";shutil.move(dist,dest);verify_sources(src,files);shutil.rmtree(src);assert not src.exists()
p,ld=W["run_direct"](dest/"entry",case/"run",case/"tmp",case/"ld");assert W["eq"](p,cp)
assert W["strict_inventory"](dest,"entry")== (m,inventory)
print("V33_OLD_CACHE_MOVED",W["receipt"](p),live,desc,ld,flush=True)

# Reuse actual v32 old positive direct-globals source graph for private/public wheel preflight.
case,src,site,anchor,selected,archive,request=setup("old_linked_receiver_wheel_negative")
files=dict(orig);files["entry.py"]+="\nimport tzdata.zoneinfo\n"+W["TZ_ENTRY"];write_graph(src,files)
cp_ref(src,src/"entry.py",[site]);verify_sources(src,files)
spec=Path(os.environ["V32_INTERSECTION_SPEC"])
spec.write_text(json.dumps(dict(entry=str(src/"entry.py"),site=str(site),request=str(request),out=str(case/"driver-out"))))

# No-direct-globals graph is the exact original c601 source in all its independent negative arms.
no=dict(cases["a_no_globals_explicit"]["files"])
case,src=bare("new_publisher_schema1_negative");write_graph(src,no);cp_ref(src,src/"entry.py")
res=src/"resources.json";res.write_text(json.dumps({"schema_version":1,"modules":[{"module":n,"files":[]} for n in ("origin","reader")]}))
out=src/"forbidden"
r=W["invoke"]([cli,"--native","build",src/"entry.py","--onefile","--resources",res,flag,"-o",out],src,W["env"],300)
print("V33_NEW_PUBLISHER_SCHEMA1",W["receipt"](r),flush=True)
assert r.returncode==1 and b"E0100" in r.stderr and "普通动态星号缺少真实封闭接收站点或源实例资格".encode() in r.stderr
absent(out);verify_sources(src,no)

# Distinct hard second root is actually imported, never a guessed/unsourced ModuleId.
case,src=bare("new_publisher_external_hard_negative");foreign=case/"external";foreign.mkdir()
files=dict(no);files["entry.py"]+="\nfrom externalmod import label\nprint(label)\n"
write_graph(src,files);write_graph(foreign,{"externalmod.py":"label='external hard source'\n"})
cp_ref(src,src/"entry.py",[foreign])
out=src/"forbidden"
r=W["invoke"]([cli,"--native","build",src/"entry.py","--onefile","-I",foreign,flag,"-o",out],src,W["env"],300)
print("V33_NEW_PUBLISHER_EXTERNAL_HARD",W["receipt"](r),flush=True)
assert r.returncode==1 and b"E0100" in r.stderr and "普通动态星号缺少真实封闭接收站点或源实例资格".encode() in r.stderr
absent(out);verify_sources(src,files)

# Same real old returned closure owner graph independently; do not let its owner token
# authorize the new publisher source. Use B source names to avoid changing either module.
fixture=ROOT/"tests/fixtures/native_discovered_owner_flow"
oldfiles={n:(fixture/n).read_bytes() for n in ("origin.py","relay.py","ledger.py","typed.py")}
oldsource=(fixture/"success.py").read_bytes()
case,src=bare("old_owner_independent");write_graph(src,{**oldfiles,"entry.py":oldsource})
cp=cp_ref(src,src/"entry.py")
jit=W["invoke"]([cli,"--native","run",src/"entry.py","--discover-owned-closures"],src,W["env"],300)
print("V33_OLD_OWNER_INDEPENDENT_JIT",W["receipt"](jit),flush=True);assert W["eq"](jit,cp)
# Verify the actual owner registration on the real generated JIT image, not import text.
jitpe,=list((src/"__pycache__").rglob("entry.dll"))
j=json.loads(subprocess.check_output(["dotnet",reader,jitpe],cwd=src))
assert sum(callarg(i,"RegisterInstanceSourceLocated") for x in j["Methods"] for i in x["IL"])==1
assert not any(callarg(i,n,"PyModuleInstances") for x in j["Methods"] for i in x["IL"] for n in ("BindReceiverStarSite","ImportReceiverStar"))
case,src=bare("new_publisher_closure_owner_negative")
star=dict(cases["b_warm_key_no_globals_explicit"]["files"]);entry=oldsource+b"\n"+star.pop("entry.py").encode()
files={**oldfiles,**star,"entry.py":entry};write_graph(src,files);cp_ref(src,src/"entry.py")
r=W["invoke"]([cli,"--native","run",src/"entry.py","--discover-owned-closures",flag],src,W["env"],300)
print("V33_NEW_PUBLISHER_CLOSURE_OWNER",W["receipt"](r),flush=True)
assert r.returncode==1 and b"E0100" in r.stderr and "普通动态星号缺少真实封闭接收站点或源实例资格".encode() in r.stderr
assert not list((src/"__pycache__").rglob("*.dll"));verify_sources(src,files)
print("V33_SCOPES_UNMERGED",flush=True)
