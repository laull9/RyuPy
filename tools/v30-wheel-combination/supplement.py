"""Complete only unexecuted v30 cross arms; preserve original red and all proven receipts."""
import json,os,runpy,shutil,sys,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
G=runpy.run_path(str(ROOT/"tools/v30-wheel-combination/graph.py"))
W,V,g,v28=G["W"],G["V"],G["g"],G["v28"]
cli=G["cli"];old_cli=Path(os.environ["OLD_CLI"]).resolve();old_runtime=os.environ["OLD_RUNTIME_SHA"]
assert old_cli.is_file() and old_cli!=cli and len(old_runtime)==64
from hard_pe import registrations,callarg
from package_pe import reject_package_receipt
def setup(label):
    case=Path(os.environ["WORKROOT"])/label;case.mkdir();src=case/"src";src.mkdir()
    version,filename,digest,blake,anchor,files=W["WHEELS"]["tzdata"]
    wheel=W["get_archive"](src,"tzdata",version,filename,digest,blake)
    archive=W["verify_archive"](wheel,digest);site=src/"installed";W["install_same_root"](site,wheel)
    W["select_data"](site,archive,anchor,files)
    request,legacy=G["request_pair"](src,archive,wheel,site,anchor,files)
    return case,src,site,anchor,files,archive,request,legacy
def arms(entry,site,anchor,request,legacy,src):
    cmds=G["arm_commands"](entry,site,anchor,request,legacy,src)
    old=[old_cli,*cmds["legacy"][1:-1],src/"old-out"]
    return {"old-v29":old,**cmds}
def jit_pair(src,entry,site,anchor,oracle,label,expect_static=None):
    rs=[]
    for tag,exe in (("old-v29",old_cli),("v30",cli)):
        cache=src/"__pycache__"
        if cache.exists():shutil.rmtree(cache)
        r=W["invoke"]([exe,"--native","run",entry,"-I",site,"--include-module",anchor],src)
        print("V30_SUPPLEMENT_JIT",label,tag,W["receipt"](r),flush=True)
        rs.append(r)
        if expect_static:assert r.returncode==1 and not r.stdout and expect_static in r.stderr and b"E0100" in r.stderr
    assert W["eq"](*rs) or (rs[0].returncode==rs[1].returncode==1 and rs[0].stdout==rs[1].stdout and G["first_diag"](rs[0])==G["first_diag"](rs[1])),rs
    if not expect_static:
        if rs[0].returncode==0:assert W["eq"](rs[0],oracle)
        else:assert G["first_diag"](rs[0]),rs
    return rs
def static_arms(src,entry,site,anchor,request,legacy,label,expected):
    ds=[]
    for arm,cmd in arms(entry,site,anchor,request,legacy,src).items():
        dest=src/("old-out" if arm=="old-v29" else arm+"-out")
        r=W["invoke"](cmd,src,W["env"],300)
        print("V30_SUPPLEMENT_STATIC",label,arm,W["receipt"](r),flush=True)
        assert r.returncode==1 and not r.stdout and expected in r.stderr and b"E0100" in r.stderr
        G["absent"](dest);ds.append(G["first_diag"](r))
    assert ds[0] and ds.count(ds[0])==3,ds
def original_mixed():
    case,src,site,anchor,files,a,req,legacy=setup("original_mixed_same_guard")
    graph=G["graph_files"](True);G["write_graph"](src,graph);entry=src/"entry.py"
    cp=G["cp_ref"](src,entry,site,"same_original")
    jit_pair(src,entry,site,anchor,cp,"locked_original",b"reader.py:1:18")
    static_arms(src,entry,site,anchor,req,legacy,"locked_original",b"reader.py:1:18")
    assert all((src/n).read_bytes()==b.encode() for n,b in graph.items())
    shutil.rmtree(src)
    print("V30_SUPPLEMENT_ORIGINAL_MIXED_OLD_STATIC_NOT_CP",flush=True)

def auto_owner():
    case,src,site,anchor,files,a,req,legacy=setup("original_owner_same_guard")
    entry=src/"entry.py";entry.write_text("from origin import callback\nprint(callback())\n"+W["TZ_ENTRY"])
    literal="ns=globals()\ndef outer(x):\n    def inner(): return x\n    return inner\ncallback=outer(7)\n"
    assert literal.replace("\n","\\n") in (ROOT/"crates/ryupy-driver/src/nested_direct_globals.rs").read_text()
    (src/"origin.py").write_text(literal);cp=G["cp_ref"](src,entry,site,"owner")
    jit_pair(src,entry,site,anchor,cp,"owner",b"origin.py:1:4")
    static_arms(src,entry,site,anchor,req,legacy,"owner",b"origin.py:1:4")
    for label,flags in [("manual",["--instance-module","origin","--instance-owned-closures"]),("discover",["--discover-owned-closures"])]:
        out=src/(label+"-wheel-out");r=W["invoke"](W["wheel_cli"](entry,site,anchor,req,out,flags),src,W["env"],300)
        print("V30_SUPPLEMENTCLI_OWNER",label,W["receipt"](r),flush=True)
        assert r.returncode!=0 and not r.stdout and not out.exists()
        assert b"--resources" in r.stderr or b"--wheel-resources" in r.stderr
    shutil.rmtree(src)
    print("V30_SUPPLEMENT_OWNER_OLD_GUARD_NOT_ACTUAL_AUTO_ISSUER",flush=True)

def candidate_files(kind):
    graph=G["graph_files"](kind in ("entry_and_hard_cache","hard_cache"))
    # Distinct new input: original star/deletion is a static negative with explicit include; never call this original equivalence.
    del graph["leaf.py"],graph["reader.py"]
    graph["entry.py"]=graph["entry.py"].replace("\nimport reader\n","\n")
    if kind=="hard_cache":
        graph["entry.py"]=graph["entry.py"][graph["entry.py"].index("import cache_reader\n"):]
    if kind=="hard_named_plain":
        del graph["lake/__init__.py"],graph["lake/child.py"]
        graph["entry.py"]="from plain import first,second\nprint('ordinary',first,second)\n"+W["TZ_ENTRY"]
        graph["plain.py"]="first='plain'\nsecond=5\n"
    return graph
def audit(pe,m,graph,kind,label,arm):
    data=V["original_pe"](pe,label+"_"+arm,"aot")
    regs,seals,_=registrations(data)
    assert not seals and set(regs)==V["cn"]["expected_modules"](graph)|{"tzdata","tzdata.zoneinfo"}
    assert {r["module_name"] for r in m["module_locations"]}=={"tzdata","tzdata.zoneinfo"}
    assert {n for n,r in regs.items() if r["kind"]==2}=={"tzdata","tzdata.zoneinfo"},regs
    assert not any(callarg(i,"RegisterInstanceSourceLocated") for x in data["Methods"] for i in x["IL"])
    assert not any(callarg(i,a) for x in data["Methods"] for i in x["IL"] for a in ("PrepareHardNamedFromList","PrepareHardRelativeFromList","ReadHardNamedFromList","OpenDeletionFlowStar","ImportDeletionFlowStar","RecordDeletionFlowStar"))
    reject_package_receipt(data)
    live=[(x["Name"],x["IL"][j-1]["Arg"]) for x in data["Methods"] for j,i in enumerate(x["IL"])
          if j and callarg(i,"PrepareSiblingClass","PyOps") and x["IL"][j-1]["Op"]=="ldstr" and str(x["IL"][j-1]["Arg"]).startswith("@linked:@live:")]
    names=("__main__","shapes") if kind=="entry_and_hard_cache" else ("shapes",) if kind=="hard_cache" else ()
    wanted={(regs[n]["init"],"@linked:@live:"+n+"#"+s) for n in names for s in ("Root","Left,"+n+"#Root","Right,"+n+"#Root","Join,"+n+"#Left,"+n+"#Right")}
    assert set(live)==wanted and len(live)==len(wanted),(arm,kind,live,wanted)
    desc=[(x["Name"],str(i["Arg"])) for x in data["Methods"] for i in x["IL"] if callarg(i,"CaptureLinkedDescriptor","PyOps")]
    assert len(desc)==len(names) and {x[0] for x in desc}=={regs[n]["init"] for n in names},desc
    print("V30_SUPPLEMENT_SCOPE",kind,arm,{"locations":m["module_locations"],"live":live,"desc":desc,"regs":{n:r["kind"] for n,r in regs.items()}},flush=True)
    return data["Methods"]
def candidate(kind):
    case,src,site,anchor,selected,archive,req,legacy=setup("new_"+kind)
    graph=candidate_files(kind);G["write_graph"](src,graph);entry=src/"entry.py"
    cp=G["cp_ref"](src,entry,site,"narrow")
    jit_pair(src,entry,site,anchor,cp,kind)
    moved=[];errors=[]
    for arm,cmd in arms(entry,site,anchor,req,legacy,src).items():
        out=src/("old-out" if arm=="old-v29" else arm+"-out")
        r=W["invoke"](cmd,src,W["env"],1200)
        print("V30_SUPPLEMENT_BUILD",kind,arm,W["receipt"](r),flush=True)
        if r.returncode:
            G["absent"](out);errors.append((arm,G["first_diag"](r)));continue
        wa=W["verify_aot"].__globals__;va=v28["stage_inputs"].__globals__
        save=(wa["runtime_sha"],va["runtime"])
        if arm=="old-v29":wa["runtime_sha"]=va["runtime"]=old_runtime
        try:
            dist,m,inv,rsp=W["verify_aot"](out,"entry")
            pe=v28["stage_inputs"](out,kind+"_"+arm)
        finally:wa["runtime_sha"],va["runtime"]=save
        if arm=="wheel":
            W["verify_wheel_manifest"](dist,m,inv,archive,site,anchor,selected)
        else:
            assert not any(n.startswith("internal/wheel-inventory/") for n in inv) and all(not x["sha256"] for x in m["resources"])
        methods=audit(pe,m,graph,kind,kind,arm)
        dest=case/("moved-"+arm);shutil.move(dist,dest);moved.append((arm,dest,m,inv,methods))
        assert W["strict_inventory"](dest,"entry")== (m,inv)
    if errors:
        assert not moved and len(errors)==3 and errors[0][1] and all(x[1]==errors[0][1] for x in errors),errors
        shutil.rmtree(src);print("V30_SUPPLEMENT_CLASS_OLD_STATIC_NOT_CP",kind,errors,flush=True);return False
    assert len(moved)==3 and all(G["normalize"](x[2])==G["normalize"](moved[0][2]) for x in moved)
    assert all(x[4]==moved[0][4] for x in moved),kind
    assert all((src/n).read_bytes()==b.encode() for n,b in graph.items())
    shutil.rmtree(src);assert not src.exists()
    obs=[]
    for arm,dest,m,inv,_ in moved:
        p,ld=W["run_direct"](dest/"entry",case/("run-"+arm),case/("tmp-"+arm),case/("ld-"+arm))
        assert W["strict_inventory"](dest,"entry")== (m,inv)
        obs.append(p);print("V30_SUPPLEMENT_MOVED",kind,arm,W["receipt"](p),ld,flush=True)
    assert all(W["eq"](x,obs[0]) for x in obs),obs
    eq=W["eq"](obs[0],cp)
    if not eq:
        # Known old hard named source omission may change the first value. A distinct OS/source error
        # would remain a red, never a CP success or a reason to skip further evidence.
        assert obs[0].returncode==0 and not obs[0].stderr and obs[0].stdout==cp.stdout.replace(b"named new 5\n",b"named old 5\n"),(kind,obs,cp)
    print("V30_SUPPLEMENT_ACTUAL_SCOPE_PE_PARITY",kind,"DUAL_CP_EQUAL",eq,flush=True)
    return True

def main():
    bad=[]
    for label,f in [("original_mixed",original_mixed),("owner",auto_owner)]:
        try:f();print("V30_SUPPLEMENT_PASS",label,flush=True)
        except Exception:traceback.print_exc();bad.append(label)
    try:
        if not candidate("entry_and_hard_cache"):
            if not candidate("hard_cache"):
                if not candidate("hard_named"):
                    assert candidate("hard_named_plain")
        print("V30_SUPPLEMENT_PASS reachable_scope",flush=True)
    except Exception:traceback.print_exc();bad.append("reachable_scope")
    print("V30_SUPPLEMENT_FAILURES",bad,flush=True);assert not bad
if __name__=="__main__":main()
