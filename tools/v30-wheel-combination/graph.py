"""Actual mixed wheel vs ordinary declared anchor plans, without using wheel as authority."""
import json,os,runpy,subprocess,sys,shutil,traceback,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];TESTS=ROOT/"tests"
# Preserve the original test's real wheel, archive, receipt, loader and SDK verifiers.
original=ROOT/"tools/wheel-byte-data-boundary-physical24/check.py"
source=original.read_text();marker="# Original two cases share one actual installed root"
assert source.count(marker)==1
W={"__file__":str(original),"__name__":"v30_wheel_helpers"}
exec(compile(source[:source.index(marker)],str(original),"exec"),W)
old=runpy.run_path(str(ROOT/"tools/v29-cache-combination/check.py"));V=old["v"];g=V["g"]
v28=runpy.run_path(str(ROOT/"tools/v28-resource-ingress-cross/check.py"))
cli,cp39,reader,proof=V["cli"],V["cp39"],V["reader"],V["proof"]
assert cli==W["cli"]
from hard_pe import registrations,callarg
from package_pe import reject_package_receipt

def write_graph(src,files):
    V["write_graph"](src,files)
def cp_ref(src,entry,site,label):
    refs=[]
    for tag,p in W["cpbins"].items():
        cwd=src.parent/(label+"-cp-"+tag);cwd.mkdir()
        env=W["clean"](cwd/"home",cwd/"tmp");env["PYTHONPATH"]=str(site)
        refs.append(W["invoke"]([p,"-SB",entry],cwd,env,180))
    assert W["eq"](*refs) and refs[0].returncode==0 and not refs[0].stderr,refs
    print("V30_GRAPH_DUAL_CP",label,W["receipt"](refs[0]),flush=True)
    return refs[0]
def request_pair(src,archive,wheel,site,anchor,files):
    req=W["write_request"](src/"wheel.json",wheel,archive,anchor,files)
    legacy=src/"legacy.json";legacy.write_text(json.dumps({"schema_version":1,"modules":[{"module":"tzdata","files":[]},{"module":anchor,"files":files}]}))
    return req,legacy
def arm_commands(entry,site,anchor,req,legacy,src):
    return {
      "legacy":[cli,"--native","build",entry,"--aot","-I",site,"--include-module",anchor,"--resources",legacy,"-o",src/"legacy-out"],
      "wheel":W["wheel_cli"](entry,site,anchor,req,src/"wheel-out")
    }
def normalize(m):
    return {"module_locations":m["module_locations"],"modules":m["modules"],"sources":m["sources"],
            "resources":[{k:v for k,v in r.items() if k!="sha256"} for r in m["resources"]],
            "default_source_plan":m.get("default_source_plan"),"scope":m["scope"]}
def graph_files(cache_on=True):
    deletion=V["dn"]["CASES"]["straight_reinsert"]["files"];V["lock_case"](deletion,TESTS/"cases/ordinary_deletion_flow/straight_reinsert")
    files={"leaf.py":deletion["leaf.py"],"reader.py":deletion["entry.py"],
           "lake/__init__.py":"first='old'\n","lake/child.py":"import lake\nlake.first='new'\nx=5\n"}
    base=""
    if cache_on:
        base=old["cache"]["CASES"]["cache_entry_dag"]["files"]["entry.py"]
        assert base.encode()==(TESTS/"e2e/phase3/m3_13_ordinary_mi_cached_entry.py").read_bytes()
        hard=old["cache"]["CASES"]["cache_hard_dag"]["files"]
        V["lock_case"](hard,TESTS/"cases/ordinary_mi_cached_dictionary/cache_hard_dag")
        files.update({"shapes.py":hard["shapes.py"],"cache_reader.py":hard["entry.py"]})
        base+="\nimport cache_reader\n"
    files["entry.py"]=base+"\nimport reader\nfrom lake import first,child\nprint('named',first,child.x)\n"+W["TZ_ENTRY"]
    return files
def first_diag(r):
    x=W["re"].search(rb"(?m)^\[E\d{4}\] Error:[^\r\n]+",r.stderr)
    return x.group(0) if x else None
def absent(out):
    assert not list(out.rglob("entry.dll")) and not list(out.rglob("*.ilc.rsp")) and not (out/"entry.dist/entry").exists()
def inspect_scope(pe,m,arm,cache_on,files,src,label):
    data=V["original_pe"](pe,label+"_"+arm,"aot")
    regs,seals,methods=registrations(data)
    assert not seals and set(regs)==V["cn"]["expected_modules"](files)|{"tzdata","tzdata.zoneinfo"},(regs,seals)
    assert {r["module_name"] for r in m["module_locations"]}=={"tzdata","tzdata.zoneinfo"}
    assert {n for n,r in regs.items() if r["kind"]==2}=={"tzdata","tzdata.zoneinfo"},regs
    assert not any(callarg(i,"RegisterInstanceSourceLocated") for x in data["Methods"] for i in x["IL"])
    assert not any(callarg(i,a) for x in data["Methods"] for i in x["IL"] for a in ("PrepareHardNamedFromList","PrepareHardRelativeFromList","ReadHardNamedFromList"))
    reject_package_receipt(data)
    V["dn"]["actual_pe"](pe,reader,src,"ILC","straight_reinsert")
    live=[(x["Name"],x["IL"][j-1]["Arg"]) for x in data["Methods"] for j,i in enumerate(x["IL"])
          if j and callarg(i,"PrepareSiblingClass","PyOps") and x["IL"][j-1]["Op"]=="ldstr" and str(x["IL"][j-1]["Arg"]).startswith("@linked:@live:")]
    wanted={(regs[n]["init"],"@linked:@live:"+n+"#"+s) for n in ("__main__","shapes")
            for s in ("Root","Left,"+n+"#Root","Right,"+n+"#Root","Join,"+n+"#Left,"+n+"#Right")} if cache_on else set()
    if cache_on:assert set(live)==wanted and len(live)==8,(arm,live,wanted)
    else:assert not live,live
    actual_desc=[(x["Name"],i["Offset"] if "Offset" in i else str(i["Arg"])) for x in data["Methods"] for i in x["IL"] if callarg(i,"CaptureLinkedDescriptor","PyOps")]
    if cache_on:assert len(actual_desc)==2 and {r[0] for r in actual_desc}=={regs[n]["init"] for n in ("__main__","shapes")}
    else:assert not actual_desc
    print("V30_EXPLICIT_SCOPE_NO_BORROW",arm,label,{"locations":m["module_locations"],"live":live,"cache_descriptors":actual_desc,"regs":{n:r["kind"] for n,r in regs.items()}},flush=True)
    return data["Methods"]
def resource_graph(case,cache_on):
    src=case/"src";src.mkdir()
    version,filename,digest,blake,anchor,files=W["WHEELS"]["tzdata"]
    wheel=W["get_archive"](src,"tzdata",version,filename,digest,blake)
    archive=W["verify_archive"](wheel,digest);site=src/"installed";W["install_same_root"](site,wheel);W["select_data"](site,archive,anchor,files)
    graph=graph_files(cache_on);write_graph(src,graph);entry=src/"entry.py"
    oracle=cp_ref(src,entry,site,"mixed")
    jit=W["invoke"]([cli,"--native","run",entry,"-I",site,"--include-module",anchor],src)
    assert W["eq"](jit,oracle),W["receipt"](jit)
    req,legacy=request_pair(src,archive,wheel,site,anchor,files);moves=[];errors=[]
    for arm,cmd in arm_commands(entry,site,anchor,req,legacy,src).items():
        out=src/(arm+"-out")
        r=W["invoke"](cmd,src,W["env"],1200)
        print("V30_EXPLICIT_MIXED_BUILD",case.name,arm,W["receipt"](r),flush=True)
        if r.returncode:
            absent(out);errors.append((arm,first_diag(r)));continue
        dist,m,inv,rsp=W["verify_aot"](out,"entry")
        if arm=="wheel":W["verify_wheel_manifest"](dist,m,inv,archive,site,anchor,files)
        else:
            assert not any(n.startswith("internal/wheel-inventory/") for n in inv)
            assert all(not x["sha256"] for x in m["resources"])
        pe=v28["stage_inputs"](out,case.name+"_"+arm)
        methods=inspect_scope(pe,m,arm,cache_on,graph,src,case.name)
        dest=case/("moved-"+arm);shutil.move(dist,dest)
        assert W["strict_inventory"](dest,"entry")== (m,inv)
        moves.append((arm,dest,m,inv,methods))
    if errors:
        assert not moves and len(errors)==2 and errors[0][1]==errors[1][1] and errors[0][1],errors
        print("V30_EXPLICIT_OLD_AND_WHEEL_SAME_STATIC_BOUNDARY",case.name,errors,flush=True)
        shutil.rmtree(src);return False
    assert len(moves)==2
    assert normalize(moves[0][2])==normalize(moves[1][2]),case.name
    assert moves[0][4]==moves[1][4],case.name
    assert all((src/n).read_bytes()==b.encode() for n,b in graph.items())
    shutil.rmtree(src);assert not src.exists()
    obs=[]
    for arm,dest,m,inv,_ in moves:
        p,ld=W["run_direct"](dest/"entry",case/("run-"+arm),case/("tmp-"+arm),case/("ld-"+arm))
        assert W["strict_inventory"](dest,"entry")== (m,inv)
        obs.append(p)
        print("V30_EXPLICIT_MIXED_MOVED",case.name,arm,W["receipt"](p),ld,flush=True)
    assert W["eq"](*obs)
    assert obs[0].returncode==0 and not obs[0].stderr
    assert obs[0].stdout in (oracle.stdout,oracle.stdout.replace(b"named new 5\n",b"named old 5\n")),(oracle,obs)
    print("V30_EXPLICIT_INGRESS_PARITY",case.name,"RESOLVED_PE_EQUAL","DUAL_CP_EQUAL",W["eq"](obs[0],oracle),flush=True)
    return True

def package_and_owner_guard(case):
    src=case/"src";src.mkdir()
    version,filename,digest,blake,anchor,files=W["WHEELS"]["tzdata"]
    wheel=W["get_archive"](src,"tzdata",version,filename,digest,blake)
    archive=W["verify_archive"](wheel,digest);site=src/"installed";W["install_same_root"](site,wheel)
    pkg=g["probe"].CASES["attach_slot"];V["lock_case"](pkg,TESTS/"cases/package_flow_receiver/attach_slot")
    graph=dict(pkg,**{"entry.py":pkg["entry.py"]+"\n"+W["TZ_ENTRY"]})
    write_graph(src,graph);entry=src/"entry.py";cp_ref(src,entry,site,"package")
    req,legacy=request_pair(src,archive,wheel,site,anchor,files)
    diag=[]
    for arm,cmd in arm_commands(entry,site,anchor,req,legacy,src).items():
        out=src/(arm+"-out");r=W["invoke"](cmd,src,W["env"],300)
        print("V30_EXPLICIT_PACKAGE_SCOPE",arm,W["receipt"](r),flush=True)
        assert r.returncode==1 and not r.stdout and b"E0100" in r.stderr and b"p/__init__.py" in r.stderr
        absent(out);diag.append(first_diag(r))
    assert diag[0]==diag[1] and diag[0],diag
    shutil.rmtree(src/"p");entry.write_text("from origin import callback\nprint(callback())\n"+W["TZ_ENTRY"])
    actual_source="ns=globals()\ndef outer(x):\n    def inner(): return x\n    return inner\ncallback=outer(7)\n"
    guard_source=(TESTS.parent/"crates/ryupy-driver/src/nested_direct_globals.rs").read_text()
    assert actual_source.replace("\n","\\n") in guard_source
    (src/"origin.py").write_text(actual_source);cp_ref(src,entry,site,"auto_owner")
    out=src/"auto-owner-wheel-out";r=W["invoke"](W["wheel_cli"](entry,site,anchor,req,out),src,W["env"],300)
    print("V30_TRUE_AUTO_OWNER_GUARD",W["receipt"](r),flush=True)
    assert r.returncode!=0 and "wheel 资源首切不授权自动/显式实例".encode() in r.stderr
    absent(out)
    for label,flags in [("manual",["--instance-module","origin","--instance-owned-closures"]),("discover",["--discover-owned-closures"])]:
        out=src/(label+"-wheel-out");r=W["invoke"](W["wheel_cli"](entry,site,anchor,req,out,flags),src,W["env"],300)
        print("V30_EXPLICIT_OWNER_CLI_GUARD",label,W["receipt"](r),flush=True)
        assert r.returncode!=0 and not r.stdout and not out.exists()
    shutil.rmtree(src)

def main():
    top=Path(os.environ["WORKROOT"])
    groups={"default_v29_combined":old["combined"],"old_owners":old["owner_controls"],
            "old_cache_pollution":lambda:old["run_old"](old["cache"],"parent_pollution"),
            "old_homonym":lambda:old["run_old"](old["owner"],"homonym_owner")}
    def mixed():
        case=top/"mixed-wheel";case.mkdir()
        # If old same-anchor schema1 itself rejects cache graph, prove a separate deletion/hardnamed scope.
        if not resource_graph(case,True):
            smaller=top/"mixed-without-cache";smaller.mkdir();assert resource_graph(smaller,False),"same-anchor non-cache graph has no actual product"
    groups["mixed_wheel_schema1"]=mixed
    def guard():
        case=top/"wheel-guard";case.mkdir();package_and_owner_guard(case)
    groups["package_owner_guard"]=guard
    bad=[]
    for name,fn in groups.items():
        try:fn();print("V30_GRAPH_PASS",name,flush=True)
        except Exception:traceback.print_exc();bad.append(name)
    print("V30_GRAPH_FAILURES",bad,flush=True);assert not bad
if __name__=="__main__":main()
