"""Exact package receiver candidate: actual registered site and source, not a metadata-anchor grant."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from fixtures import CASES,HASHES
from hard_pe import registrations,callarg,ldftn,newobj,local_index
from slot_pe import check_slot
from package_pe import audit_package_sites,reject_package_receipt
NONCONFLICT={"metadata_flow_no_conflict","source_retry_no_conflict","owner_retry_no_conflict"}
NEW_POS={"plain_receiver","nested_receiver","old_flow_receiver","hidden_receiver","many_sites","attach_slot","retry_source","retry_owner"}
STATIC={"wrong_level","absolute_star","explicit_source","symlink_receiver","hardlink_receiver","symlink_leaf","hardlink_leaf","symlink_ancestor","hardlink_ancestor","package_as_source_guard","static_consumer_guard"}
MUTATION={"metadata_redirect","cache_alias","child_attach_active","external_context","path_removed"}
PACKAGE_SITES={
 "plain_receiver":[("p","leaf",0,3,["key"])],
 "nested_receiver":[("canopy.inner","leaf",0,3,["token"])],
 "old_flow_receiver":[("yard","leaf",0,1,["key"])],
 "hidden_receiver":[("p","leaf",0,2,["key"])],
 "many_sites":[("p","left",0,3,["key"]),("p","right",0,1,["key"]),("p","left",1,3,["key"])],
 "attach_slot":[("p","leaf",0,3,["leaf"])],
 "retry_source":[("p","leaf",0,3,["journal","key"])],
 "retry_owner":[("p","leaf",0,3,["key"])],
 "metadata_redirect":[("p","leaf",0,3,["key"])],
 "cache_alias":[("p","leaf",0,3,["key"])],
 "child_attach_active":[("p","leaf",0,3,["leaf"])],
 "external_context":[("p","leaf",0,3,["key"])],
 "path_removed":[("p","leaf",0,3,["key"])],
}
def hard_slot(owner,alias,target,member,level=1,stars=1):
    return (owner,alias,target,True,False,None,stars,("relative",target,target.rsplit(".",1)[1],member,[member],[],level),False)
SLOTS={
 "plain_receiver":hard_slot("p","key","p.initial","value"),
 "nested_receiver":hard_slot("canopy.inner","token","canopy.initial","value",2),
 "old_flow_receiver":("yard","key","initial",True,False),
 "hidden_receiver":hard_slot("p","key","p.initial","value"),
 "many_sites":hard_slot("p","key","p.initial","value",1,3),
 "attach_slot":hard_slot("p","leaf","p.initial","value"),
 "retry_source":hard_slot("p","key","p.initial","value"),
 "retry_owner":hard_slot("p","key","p.initial","value"),
 "metadata_redirect":hard_slot("p","key","p.initial","value"),
 "cache_alias":hard_slot("p","key","p.initial","value"),
 "child_attach_active":hard_slot("p","leaf","p.initial","value"),
 "external_context":hard_slot("p","key","p.initial","value"),
 "path_removed":hard_slot("p","key","p.initial","value"),
 "ordinary_relative_control":hard_slot("p.consumer","key","p.initial","key"),
}
GUARD_PREFIX={
 "metadata_redirect":b"",
 "cache_alias":b"",
 "child_attach_active":b"before initial\nduring initial\n",
 "external_context":b"redirected\n",
 "path_removed":b"",
}
GUARD_REASON={
 "metadata_redirect":b"package flow receiver context changed",
 "cache_alias":b"package flow source or receiver changed",
 "child_attach_active":b"package flow source or receiver changed",
 "external_context":b"unverified package flow receiver site",
 "path_removed":b"package flow receiver context changed",
}
def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()

def physical_mutation(src,name):
    if name in ("symlink_receiver","hardlink_receiver"):p=src/"p/__init__.py"
    elif name in ("symlink_leaf","hardlink_leaf"):p=src/"p/leaf.py"
    elif name in ("symlink_ancestor","hardlink_ancestor"):p=src/"canopy/__init__.py"
    else:return
    original=p.read_bytes();real=src/"_physical_other.py";p.rename(real)
    if name.startswith("symlink"):p.symlink_to(real)
    else:os.link(real,p)
    assert p.read_bytes()==original and (p.is_symlink() if name.startswith("symlink") else p.lstat().st_nlink==2)
    print("ACTUAL_PHYSICAL_ALIAS",name,str(p.relative_to(src)),str(real.relative_to(src)),p.is_symlink(),p.lstat().st_nlink,flush=True)

def audit_old(pe,star_reader,reader,w,name,phase):
    status,out,err=run(["dotnet",reader,pe],w);assert status==0 and not err,(name,phase,status,err)
    data=json.loads(out);regs,seals,methods=registrations(data)
    print("ACTUAL_PE",name,phase,data["Sha256"],json.dumps(regs,ensure_ascii=False),"seals",json.dumps(seals),flush=True)
    status,out,err=run(["dotnet",star_reader,pe],w)
    assert status==0 and not err,(name,phase,status,err)
    rows=[v.split() for v in out.decode().splitlines()]
    print("ACTUAL_STAR",name,phase,rows,flush=True)
    if name in NONCONFLICT:
        expected="journal,key" if name=="source_retry_no_conflict" else "key"
        assert [tuple(r[1:5]) for r in rows if r[0]=="IMPORT"]==[("annotation","p","p.leaf",expected)],(name,rows)
        assert [tuple(r[1:3]) for r in rows if r[0]=="OPEN"]==[("annotation","p.leaf")],(name,rows)
        assert not any(r[0]=="RECORD" and r[2]=="absent" for r in rows),(name,rows)
        assert regs["p"]["kind"]==regs["p.leaf"]["kind"],(name,regs)
        print("ACTUAL_PACKAGE_RECEIVER_KIND",name,phase,regs["p"]["kind"],regs["p.leaf"]["kind"],flush=True)
    if name=="metadata_flow_no_conflict":
        p=regs["p"];assert p["kind"]==regs["p.leaf"]["kind"]==regs["p.child"]["kind"]==(1 if phase=="JIT" else 2),(name,phase,regs)
        il=methods[p["init"]]["IL"];star=[i for i,x in enumerate(il) if callarg(x,"ImportAnnotationFlowStar")]
        prep=[i for i,x in enumerate(il) if callarg(x,"PrepareHardRelativeFromList")]
        reads=[i for i,x in enumerate(il) if callarg(x,"ReadHardNamedFromList")]
        assert len(star)==len(prep)==len(reads)==1 and star[0]<prep[0]<reads[0],(name,star,prep,reads)
        tail=il[prep[0]-3:prep[0]];assert tail[0]["Op"]=="ldnull" and ldftn(tail[1])==p["getter"] and "p" in seals and "p.child" in seals,(name,tail,seals)
        newobj(tail[2],"PyModuleGet")
        assert il[reads[0]-1]["Op"]=="ldstr" and il[reads[0]-1]["Arg"]=="value" and local_index(il[reads[0]-2],"ldloc")==local_index(il[prep[0]+1],"stloc")
        print("ACTUAL_OLD_METADATA_FLOW_AND_RELATIVE",phase,[il[i[0]]["Offset"] for i in (star,prep,reads)],"owner",p["init"],"getter",p["getter"],flush=True)


def inspect(pe,star_reader,reader,w,name,phase,files):
    status,out,err=run(["dotnet",reader,pe],w);assert status==0 and not err,(name,phase,status,err)
    data=json.loads(out)
    if name in NONCONFLICT:
        reject_package_receipt(data);audit_old(pe,star_reader,reader,w,name,phase);return
    status,out,err=run(["dotnet",star_reader,pe],w);assert status==0 and not err,(name,phase,status,err)
    rows=[v.split() for v in out.decode().splitlines()]
    print("ACTUAL_STAR",name,phase,rows,flush=True)
    if name=="ordinary_relative_control":
        reject_package_receipt(data)
        assert [tuple(r[1:5]) for r in rows if r[0]=="IMPORT"]==[("annotation","p.consumer","p.origin","key")],rows
    else:
        audit_package_sites(data,rows,PACKAGE_SITES[name],files,phase)
    check_slot(pe,reader,*SLOTS[name])

def case(cli,cp39,cp312,star_reader,reader,name,files):
    with tempfile.TemporaryDirectory(prefix="ryu-package-flow-physical-") as td:
        w=Path(td);src=w/"src";src.mkdir()
        for f,script in files.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(script,encoding="utf-8")
        physical_mutation(src,name);entry=src/"entry.py"
        hashes={f:sha((src/f).read_bytes()) for f in files}
        assert hashes==HASHES[name],(name,hashes,HASHES[name])
        cp=[run([x,"-BS",entry],w) for x in (cp39,cp312)]
        print("CP_RAW",name,cp[0],cp[1],hashes,flush=True)
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
        native=run([cli,"--native","run",entry],w)
        print("JIT",name,native,"matches_cp",native==cp[0],flush=True)
        out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w)
        print("BUILD",name,built[0],built[2].decode(errors="replace"),flush=True)
        jitpe=src/"__pycache__/entry/internal/entry.dll"
        if built[0]!=0:
            assert name in STATIC|MUTATION and native[0]!=0 and b"E0100" in native[2] and b"E0100" in built[2] and not jitpe.is_file() and not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll")),(name,native,built)
            print("STATIC_NEGATIVE_NOT_CP",name,flush=True);return "static_negative_not_cp"
        assert list(out.rglob("*.ilc.rsp")),built
        pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
        audits=[]
        if name not in STATIC:
            for phase,path in (("JIT",jitpe),("ILC",pe)):
                try:inspect(path,star_reader,reader,w,name,phase,files)
                except Exception:traceback.print_exc();audits.append(phase)
        else:
            for phase,path in (("JIT",jitpe),("ILC",pe)):
                if not path.is_file():continue
                status,raw,err=run(["dotnet",reader,path],w)
                if status==0 and not err:
                    data=json.loads(raw);rs,ss,ms=registrations(data);print("UNEXPECTED_PE",name,phase,data["Sha256"],rs,ss,flush=True)
                    for m in ms.values():
                        for x in m["IL"]:
                            if callarg(x,"SealPackageFlowSite") or callarg(x,"ImportPackageFlowStar"):print("UNEXPECTED_SITE",m["Name"],x,flush=True)
        assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
        folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
        moved=run([exe],empty,env);print("MOVED",name,moved,"matches_cp",moved==cp[0],sha(exe.read_bytes()),flush=True)
        trace=[v.read_bytes().lower() for v in w.glob("trace.*")]
        assert sum(b"transferring control:" in v for v in trace)>=2 and not any(k in t for t in trace for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
        assert not audits,(name,audits)
        if name in STATIC:raise AssertionError(("unproven static case unexpectedly built",name,native,moved,cp))
        if name in MUTATION and not (name=="path_removed" and native==moved==cp[0]):
            expected=(1,GUARD_PREFIX[name],b"NotImplementedError: legacy star import: "+GUARD_REASON[name]+b"\n")
            assert native==moved==expected,(name,native,moved,expected)
            print("RUNTIME_NEGATIVE_NOT_CP",name,flush=True);return "runtime_negative_not_cp"
        assert native==moved==cp[0],(name,native,moved,cp)
        print("CP_PHYSICAL_EQUAL",name,flush=True)
        return "native_cp_equal"
def main():
    cli,cp39,cp312,star_reader,reader=map(lambda p:Path(p).resolve(),sys.argv[1:6]);selected=set(sys.argv[6:])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    assert set(CASES)==NONCONFLICT|NEW_POS|STATIC|MUTATION|{"ordinary_relative_control"}
    results={};failed=[]
    for name,files in CASES.items():
        if selected and name not in selected:continue
        try:results[name]=case(cli,cp39,cp312,star_reader,reader,name,files)
        except Exception:traceback.print_exc();failed.append(name)
    print("PACKAGE_FLOW_RECEIVER_GATE",json.dumps(results,sort_keys=True),"failures",failed,flush=True)
    assert not failed
if __name__=="__main__":main()
