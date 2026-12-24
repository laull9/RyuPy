"""v21 ordinary alias slot composition: actual source/owner/receipt, not package receiver authority."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from fixtures import CASES,NEW_CASES,SOURCE_REFS
from slot_pe import check_slot
from hard_pe import registrations,instance_owner,linked_namespace_capture
POS={"multi_live","retry_safe","nested_local","old_hidden_alias","old_static_sibling","relative_alias","absolute_fromlist_alias","owner_independent","linked_value_control"}
RUNTIME={"failure_retry"}
STATIC={"conditional_after","conditional_before","conditional_untaken","dataclass_guard","exception_guard","mixed_same_key_guard","owner_receiver_guard","conditional_class_guard","implicit_write_guard","qualified_static_guard","descriptor_guard","package_receiver_guard"}
ASYMMETRIC={"linked_value_guard"}
DEF={"conditional_after","conditional_before","conditional_untaken"}
EXPECTED={
 "multi_live":[("annotation","__main__","left","key"),("flow","__main__","right","key"),("annotation","__main__","left","key")],
 "retry_safe":[("annotation","consumer","origin","journal,provider")],
 "failure_retry":[("annotation","consumer","origin","journal,provider")],
 "nested_local":[("annotation","__main__","origin","key")],
 "old_hidden_alias":[("hidden","__main__","origin","key")],
 "old_static_sibling":[("static","p.consumer","p.origin","value")],
 "relative_alias":[("annotation","p.consumer","p.origin","key")],
 "absolute_fromlist_alias":[("annotation","__main__","p.origin","key")],
 "owner_independent":[("annotation","__main__","origin","key")],
 "linked_value_control":[],
 "linked_value_guard":[("annotation","use","origin","key")],
}
SLOTS={
 "multi_live":("__main__","key","initial",True,True,None,3),
 "retry_safe":("consumer","provider","initial",True,False,"RegisterRetryAwareSourceLocated"),
 "failure_retry":("consumer","provider","initial",True,True,"RegisterCallableRetrySourceLocated"),
 "nested_local":("__main__","key","initial",True,False),
 "old_hidden_alias":("__main__","key","initial",True,False),
 "relative_alias":("p.consumer","key","p.initial",True,False,None,1,("relative","p.initial","initial","key",["key"],[])),
 "absolute_fromlist_alias":("__main__","key","p",True,False,None,1,("absolute","p","","first",["first","switch"],["first"])),
 "owner_independent":("__main__","key","initial",True,False),
 "linked_value_guard":("use","key","initial",True,False),
}
def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()
def gitblob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

def inspect(pe,inspector,reader,w,name,phase):
    status,out,err=run(["dotnet",reader,pe],w)
    assert status==0 and not err,(name,phase,status,err)
    data=json.loads(out);regs,seals,methods=registrations(data)
    print("ACTUAL_PE",name,phase,data["Sha256"],json.dumps(regs,ensure_ascii=False),json.dumps(seals),flush=True)
    status,out,err=run(["dotnet",inspector,pe],w);assert status==0 and not err,(name,status,err)
    rows=[x.split() for x in out.decode().splitlines()]
    print("ACTUAL_FLOW",name,phase,rows,flush=True)
    expected=EXPECTED[name]
    imports=[tuple(r[1:5]) for r in rows if r[0]=="IMPORT"]
    opens=[tuple(r[1:3]) for r in rows if r[0]=="OPEN"]
    records=[tuple(r[1:3]) for r in rows if r[0]=="RECORD"]
    assert sorted(imports)==sorted(expected),(name,phase,rows,expected)
    assert sorted(opens)==sorted(set((mode,src) for mode,_,src,_ in expected if mode!="static")),(name,phase,rows)
    assert all(key not in {"absent","ghost"} for _,key in records),(name,records)
    if name=="multi_live":
        assert imports==expected and records.count(("left","key"))==1 and ("right","key") in records,(name,records,imports)
    if name in SLOTS:check_slot(pe,reader,*SLOTS[name])
    if name in ("relative_alias","absolute_fromlist_alias") and phase=="ILC":
        target="p.initial" if name=="relative_alias" else "p"
        assert regs[target]["kind"]==2 and regs["__main__"]["kind"]==0,(name,regs)
    if name in ("relative_alias","absolute_fromlist_alias") and phase=="JIT":
        target="p.initial" if name=="relative_alias" else "p"
        assert regs[target]["kind"]==1,(name,regs)
    if name=="owner_independent":instance_owner(data,"plugin")
    if name in ("linked_value_control","linked_value_guard"):
        hits=linked_namespace_capture(data)
        if name=="linked_value_control" and phase=="ILC":
            assert any("::__module_main" in method or "___module_main[" in method for method,_,_,_ in hits),(name,phase,hits)
            assert any(("ldstr","key") in tail for _,_,_,tail in hits),(name,hits)
        if name=="linked_value_guard":assert not hits,(name,phase,hits)

def move_built(w,src,out,name):
    assert list(out.rglob("*.ilc.rsp")),(name,"no ILC")
    assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
    folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe)
    shutil.rmtree(src);shutil.rmtree(out)
    empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
    moved=run([exe],empty,env)
    print("MOVED",name,moved,sha(exe.read_bytes()),flush=True)
    trace=[v.read_bytes().lower() for v in w.glob("trace.*")]
    assert sum(b"transferring control:" in v for v in trace)>=2 and not any(k in t for t in trace for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir()),name
    return moved

def case(cli,cp39,cp312,inspector,reader,repo,name,files):
    with tempfile.TemporaryDirectory(prefix="ryu-v21-cross-") as td:
        w=Path(td);src=w/"src";src.mkdir()
        for f,script in files.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(script,encoding="utf-8")
            if name not in NEW_CASES and name in POS|RUNTIME:assert (repo/"tests/cases/flow_alias"/name/f).read_bytes()==p.read_bytes(),(name,f)
            if f in SOURCE_REFS.get(name,{}):
                actual=SOURCE_REFS[name][f];old=(repo/actual[0]).read_bytes()
                assert gitblob(old)==actual[1],(name,f,actual)
                assert p.read_bytes().startswith(old) if len(actual)==3 else p.read_bytes()==old,(name,f,actual)
        entry=src/"entry.py"
        cp=[run([x,"-BS",entry],w) for x in (cp39,cp312)]
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
        print("CP_RAW",name,cp[0],{f:sha((src/f).read_bytes()) for f in files},flush=True)
        native=run([cli,"--native","run",entry],w)
        print("JIT",name,native,"matches_cp",native==cp[0],flush=True)
        out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w)
        print("BUILD",name,built[0],built[2].decode(errors="replace"),flush=True)
        jitpe=src/"__pycache__/entry/internal/entry.dll"
        if name in STATIC|ASYMMETRIC and built[0]!=0:
            assert b"E0100" in built[2] and not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll")),(name,built)
            if name in ASYMMETRIC and native==cp[0]:
                inspect(jitpe,inspector,reader,w,name,"JIT")
                print("JIT_DYNAMIC_ONLY",name,"not_aot",flush=True)
            else:
                assert native[0]!=0 and b"E0100" in native[2] and not jitpe.is_file(),(name,native)
            if name in DEF:assert "含额外写入".encode() in native[2] and "含额外写入".encode() in built[2],(name,native,built)
            print("STATIC_GUARD_NOT_CP",name,flush=True);return
        assert built[0]==0 and list(out.rglob("*.ilc.rsp")),(name,built)
        pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
        audit_errors=[]
        if name in EXPECTED:
            for phase,path in (("JIT",jitpe),("ILC",pe)):
                try:inspect(path,inspector,reader,w,name,phase)
                except Exception:traceback.print_exc();audit_errors.append(phase)
        else:
            for phase,path in (("JIT",jitpe),("ILC",pe)):
                if not path.is_file():continue
                status,raw,err=run(["dotnet",reader,path],w)
                if status==0 and not err:
                    data=json.loads(raw);rs,ss,ms=registrations(data);print("UNEXPECTED_PE",name,phase,data["Sha256"],rs,ss,flush=True)
                    linked_namespace_capture(data)
        moved=move_built(w,src,out,name)
        if name in STATIC|ASYMMETRIC:raise AssertionError(("unexpected negative build",name,native,moved,cp,audit_errors))
        expected=cp[0]
        if name in RUNTIME:expected=(1,b"before initial\nfailed 1 False False\n",b"NotImplementedError: retry of a failed static module with unproven callable ownership requires independent execution state\n")
        assert native==moved==expected and not audit_errors,(name,native,moved,expected,audit_errors)
        if name in RUNTIME:print("RUNTIME_NEGATIVE_NOT_CP",name,moved,flush=True)
        else:print("CP_PHYSICAL_EQUAL",name,flush=True)

def main():
    cli,cp39,cp312,inspector,reader=map(lambda p:Path(p).resolve(),sys.argv[1:6]);selected=set(sys.argv[6:])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    assert set(CASES)==POS|RUNTIME|STATIC|ASYMMETRIC
    failed=[]
    for name,files in CASES.items():
        if selected and name not in selected:continue
        try:case(cli,cp39,cp312,inspector,reader,Path.cwd(),name,files)
        except Exception:traceback.print_exc();failed.append(name)
    print("V21_ALIAS_CROSS_FAILURES",failed,flush=True);assert not failed
if __name__=="__main__":main()
