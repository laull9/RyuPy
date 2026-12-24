"""v20 actual combination gate: no provider, no foreign code, no source receiver expansion."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from fixtures import CASES,SOURCE_REFS
from old_package_fixtures import CASES as OLD_PACKAGE
POS={"ordered","retry","search_path","eager_mapping","multi_mode","no_overlap_control","metadata_plain","relative_relay","conditional_source"}
STATIC={"plain_receiver"}
RUNTIME={"external_protocol","reentry"}
EXPECTED={
 "ordered":[("annotation","__main__","origin","events,held,first,only")],
 "retry":[("annotation","consumer","origin","journal,value,final")],
 "search_path":[("annotation","__main__","annleaf","datum")],
 "eager_mapping":[],
 "multi_mode":[
    ("hidden","__main__","fixtures.star_hidden_mixed.relay","before,ordinary,payload,advance,after"),
    ("flow","fixtures.star_hidden_mixed.relay","fixtures.star_hidden_mixed.old","ordinary"),
    ("hidden","fixtures.star_hidden_mixed.relay","fixtures.star_hidden_mixed.state","payload,advance"),
    ("annotation","__main__","annleaf","datum"),
    ("static","__main__","static_leaf","val"),
 ],
 "no_overlap_control":[("annotation","p","p.leaf","token")],
 "metadata_plain":[],
 "relative_relay":[("annotation","__main__","p.relay","marker,payload"),("annotation","p.relay","p.leaf","payload")],
 "conditional_source":[("flow","__main__","source","flag,result")],
 "external_protocol":[("annotation","__main__","origin","value")],
 "reentry":[("annotation","__main__","origin","value,mutate,other")],
}
def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr

def hashbytes(b):return hashlib.sha256(b).hexdigest()
def gitblob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def callarg(row,name,owner="PyModules"):
    return row["Op"]=="call" and str(row["Arg"]).startswith("[RyuPy.Runtime]RyuPy.Runtime."+owner+"::"+name+"[")
def ldftn(row):
    assert row["Op"]=="ldftn" and str(row["Arg"]).startswith("RyuPy.Generated.Module::"),row
    return row["Arg"]
def newobj(row,kind):
    assert row["Op"]=="newobj" and str(row["Arg"]).startswith("[RyuPy.Runtime]RyuPy.Runtime."+kind+"::.ctor["),row
def registrations(data):
    regs={}; seals={}; methods={m["Name"]:m for m in data["Methods"]}
    for method in data["Methods"]:
        il=method["IL"]
        if "::__init_functions[" not in method["Name"]:continue
        for i,x in enumerate(il):
            regtype=next((k for k in ("RegisterSourceLocated","RegisterRetryAwareSourceLocated","RegisterCallableRetrySourceLocated") if callarg(x,k)),None)
            if regtype:
                t=il[i-16:i]
                assert len(t)==16 and [v["Op"] for v in t[:5]]==["ldstr","ldstr","ldstr","ldc.i8","ldstr"],(method["Name"],t)
                owner,pkg,file,kind,where=(v["Arg"] for v in t[:5])
                assert owner not in regs and t[7]["Op"]==t[10]["Op"]==t[13]["Op"]=="ldnull",t
                init,getter,setter=[ldftn(t[j]) for j in (8,11,14)]
                for j,k in [(9,"PyModuleInit"),(12,"PyModuleGet"),(15,"PyModuleSet")]:newobj(t[j],k)
                assert init in methods and getter in methods and setter in methods,(init,getter,setter)
                regs[owner]={"package":pkg,"file":file,"kind":int(kind),"where":where,"init":init,"getter":getter,"setter":setter,"registration":regtype}
            if callarg(x,"SealHardNamedSource"):
                t=il[i-4:i]
                assert t[0]["Op"]=="ldstr" and t[1]["Op"]=="ldnull",t
                owner=t[0]["Arg"];init=ldftn(t[2]);newobj(t[3],"PyModuleInit")
                assert owner in regs and init==regs[owner]["init"] and owner not in seals,(t,regs)
                seals[owner]=init
    return regs,seals,methods

def local_index(v,op):
    if v["Op"] in (op,op+".s"):return int(v["Arg"])
    assert v["Op"] in (op+".0",op+".1",op+".2",op+".3"),v
    return int(v["Op"][-1])
def audit_hard(name,phase,regs,seals,methods):
    # Existing Kind1/Kind2 project families must be actually registered as themselves;
    # ordinary modules outside that family remain Kind0 in AOT.
    families={
      "metadata_plain":("p","p.child"),
      "relative_relay":("p","p.relay","p.leaf","p.values"),
      "search_path":("haven","haven.unit"),
    }
    if name in families:
        for owner in families[name]:
            info=regs[owner];assert info["kind"]==(1 if phase=="JIT" else 2),(name,phase,owner,info)
            assert info["where"].endswith(owner.replace(".","/")+("/__init__.py" if info["file"]=="__init__.py" else ".py")),info
        if phase!="JIT":
            assert regs["__main__"]["kind"]==0,(name,regs)
            if name=="search_path":assert regs["annleaf"]["kind"]==0,regs
    if name=="no_overlap_control":
        actual=[regs[o]["kind"] for o in ("p","p.leaf")]
        assert actual==[1,1] if phase=="JIT" else actual in ([0,0],[2,2]),(phase,regs)
        print("ACTUAL_OLD_RECEIVER_KIND",phase,actual,flush=True)
    relative={"metadata_plain":("p","child","value","p.child"),"relative_relay":("p.relay","values","marker","p.values")}
    calls=[]
    for m in methods.values():
        il=m["IL"]
        for i,x in enumerate(il):
            if callarg(x,"PrepareHardRelativeFromList"):
                t=il[i-13:i]
                assert len(t)==13 and [v["Op"] for v in t]==[
                   "ldstr","ldstr","ldc.i8","ldc.i4.1","newarr","dup","ldc.i4.0","ldstr","stelem","ldstr","ldnull","ldftn","newobj"],(name,m["Name"],t)
                getter=ldftn(t[-2]);newobj(t[-1],"PyModuleGet")
                owners=[o for o,r in regs.items() if r["getter"]==getter]
                assert len(owners)==1 and owners[0] in seals and m["Name"]==regs[owners[0]]["init"],(name,owners,t)
                owner=owners[0];raw,level,member,encoded=(t[j]["Arg"] for j in (1,2,7,9))
                assert name in relative and (owner,raw,member,encoded.split("\t")[0])==relative[name],(name,t,owners)
                assert int(level)==1 and encoded.split("\t")[0] in seals,(name,t,seals)
                reads=[(j,v) for j,v in enumerate(il) if callarg(v,"ReadHardNamedFromList") and j>i]
                assert len(reads)==1 and il[reads[0][0]-1]["Op"]=="ldstr" and il[reads[0][0]-1]["Arg"]==member,(name,reads,t)
                assert local_index(il[i+1],"stloc")==local_index(il[reads[0][0]-2],"ldloc"),(name,reads,t)
                print("HARD_RELATIVE",name,phase,owner,raw,level,member,encoded,"getter",getter,"prepare",x["Offset"],"read",reads[0][1]["Offset"],flush=True)
                calls.append((owner,x["Offset"],reads[0][1]["Offset"],m["Name"]))
    if name in relative:assert len(calls)==1,(name,calls)
    if name=="relative_relay":
        owner,prep,read,method=calls[0]
        star=[v["Offset"] for v in methods[method]["IL"] if callarg(v,"ImportAnnotationFlowStar")]
        assert len(star)==1 and prep<read<star[0],(name,phase,prep,read,star)
    if name=="search_path":
        m=methods[regs["__main__"]["init"]];il=m["IL"]
        prep=[i for i,v in enumerate(il) if callarg(v,"PrepareHardNamedFromList")]
        reads=[i for i,v in enumerate(il) if callarg(v,"ReadHardNamedFromList")]
        assert len(prep)==1 and len(reads)==2 and prep[0]<reads[0]<reads[1],(name,prep,reads)
        assert [(il[i-1]["Op"],il[i-1]["Arg"]) for i in reads]==[("ldstr","token"),("ldstr","unit")],reads
        assert all(local_index(il[i-2],"ldloc")==local_index(il[prep[0]+1],"stloc") for i in reads),reads
        assert "haven" in seals and "haven.unit" in seals,(name,seals)
        args=il[max(0,prep[0]-20):prep[0]]
        assert any(v["Op"]=="ldstr" and v["Arg"]=="haven" for v in args),args
        assert any(v["Op"]=="ldstr" and v["Arg"]=="token" for v in args) and any(v["Op"]=="ldstr" and v["Arg"]=="unit" for v in args),args
        print("HARD_ORDERED_PREPARE",phase,il[prep[0]]["Offset"],[il[i]["Offset"] for i in reads],flush=True)
    if name=="no_overlap_control":assert not calls and not seals,(name,calls,seals)
    if name=="reentry":
        origin=methods[regs["origin"]["init"]]["IL"];mutate=methods[regs["mutate"]["init"]]["IL"]
        def imports(il,target):
            return [(i,x["Offset"]) for i,x in enumerate(il) if callarg(x,"Import") and i>0 and il[i-1]["Op"]=="ldstr" and il[i-1]["Arg"]==target]
        a=imports(origin,"mutate");b=imports(mutate,"origin")
        setters=[(i,x) for i,x in enumerate(mutate) if callarg(x,"SetAttr","PyPic") or callarg(x,"SetAttr","PyOps")]
        extra=[(i,x) for i,x in setters if any(q["Op"]=="ldstr" and q["Arg"]=="extra" for q in mutate[max(0,i-10):i])]
        print("REENTRY_ACTUAL_IMPORT_WRITE",phase,a,b,[(i,x["Offset"],x["Arg"]) for i,x in extra],flush=True)
        assert len(a)==len(b)==len(extra)==1 and b[0][0]<extra[0][0],(name,a,b,setters,extra)
        assert regs["__main__"]["init"]!=regs["origin"]["init"]!=regs["mutate"]["init"],regs
    if name=="conditional_source":
        m=methods[regs["source"]["init"]]
        finish=[v["Offset"] for v in m["IL"] if callarg(v,"FinalizeOrdinaryClass","PyOps")]
        assert len(finish)==1,(name,phase,finish)
        print("REAL_CLASS_PUBLICATION",phase,regs["source"]["init"],finish,flush=True)

def inspect(pe,inspector,reader,w,name,phase):
    got=run(["dotnet",inspector,pe],w);assert got[0]==0 and not got[2],(name,phase,got)
    rows=[x.split() for x in got[1].decode().splitlines()]
    imports=[tuple(r[1:5]) for r in rows if r[0]=="IMPORT"]
    opens=[tuple(r[1:3]) for r in rows if r[0]=="OPEN"]
    records=[tuple(r[1:3]) for r in rows if r[0]=="RECORD"]
    print("ACTUAL_FLOW",name,phase,rows,flush=True)
    got=run(["dotnet",reader,pe],w);assert got[0]==0 and not got[2],(name,got)
    d=json.loads(got[1]);regs,seals,methods=registrations(d)
    print("ACTUAL_PE",name,phase,d["Sha256"],json.dumps(regs,ensure_ascii=False),json.dumps(seals),flush=True)
    expected=EXPECTED[name]
    assert sorted(imports)==sorted(expected),(name,phase,rows,expected)
    assert sorted(opens)==sorted(set((mode,source) for mode,_,source,_ in expected if mode!="static")),(name,phase,rows)
    assert all(key not in {"absent","missing","_Local"} for _,key in records),(name,rows)
    for row in rows:
        if row[0]=="RECORD":assert any(r[0]=="OPEN" and r[2]==row[1] and r[3]==row[3] for r in rows),(name,row,rows)
    if name=="ordered":assert sorted(records)==sorted(("origin",k) for k in ("events","held","first","only")),(name,records)
    if name=="conditional_source":assert ("source","flag") in records and ("source","result") in records,(name,records)
    if name=="relative_relay":assert records.count(("p.relay","marker"))==1 and records.count(("p.leaf","payload"))==1,(name,records)
    if name=="reentry":assert sorted(records)==sorted(("origin",k) for k in ("value","mutate","other")),(name,records)
    audit_hard(name,phase,regs,seals,methods)

def case(cli,cp39,cp312,inspector,reader,repo,name,files):
    if name in ("plain_receiver","metadata_plain","no_overlap_control"):assert files==OLD_PACKAGE[name],name
    with tempfile.TemporaryDirectory(prefix="ryu-v20-sources-") as td:
        w=Path(td);src=w/"src";src.mkdir()
        for f,script in files.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(script,encoding="utf-8")
            if f in SOURCE_REFS.get(name,{}):
                actual=SOURCE_REFS[name][f];old=(repo/actual[0]).read_bytes()
                assert gitblob(old)==actual[1],(name,f,actual)
                assert p.read_bytes().startswith(old) if len(actual)==3 else p.read_bytes()==old,(name,f,actual)
        if name=="reentry":
            assert {f:hashbytes((src/f).read_bytes()) for f in files}=={"origin.py":"d281594ebcdb7ce255fc9b8ad3a6ecf0b3f0375312fd82ddba6d3c9059c6ac4b","mutate.py":"86344daea7dfdac1667f0a6b01d975e29b6a9ca0f3e31cba67965b8dcfabc92a","entry.py":"47635478c48a6682f6721096c3f3d895c8e3958d2004edf9fe8ee9d982dc6c98"}
        entry=src/"entry.py";cp=[run([x,"-BS",entry],w) for x in (cp39,cp312)]
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
        print("CP_RAW",name,cp[0],{f:hashbytes((src/f).read_bytes()) for f in files},flush=True)
        native=run([cli,"--native","run",entry],w)
        print("JIT",name,native,"matches_cp",native==cp[0],flush=True)
        out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w)
        print("BUILD",name,built[0],built[2].decode(errors="replace"),flush=True)
        if name in STATIC:
            assert native[0]!=0 and built[0]!=0 and b"E0100" in native[2] and b"E0100" in built[2] and not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll")) and not (src/"__pycache__/entry/internal/entry.dll").exists(),(name,native,built)
            print("STATIC_NEGATIVE_NOT_CP",name,flush=True);return
        expected=cp[0]
        if name=="external_protocol":
            expected=(1,b"changed annotation mapping\n",b"NotImplementedError: legacy star import: annotation flow module protocol changed\n")
        elif name=="reentry":
            expected=(1,b"extra published\n",b"NotImplementedError: legacy star import: unverified flow source or owner\n")
        assert built[0]==0 and list(out.rglob("*.ilc.rsp")),(name,built)
        pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
        audit_errors=[]
        for phase,path in (("JIT",src/"__pycache__/entry/internal/entry.dll"),("ILC",pe)):
            try:inspect(path,inspector,reader,w,name,phase)
            except Exception:traceback.print_exc();audit_errors.append(phase)
        assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
        folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
        moved=run([exe],empty,env);print("MOVED",name,moved,"matches_cp",moved==cp[0],hashbytes(exe.read_bytes()),flush=True)
        raw_ok=(native==moved==expected)
        trace=[v.read_bytes().lower() for v in w.glob("trace.*")]
        assert sum(b"transferring control:" in v for v in trace)>=2 and not any(k in t for t in trace for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
        assert raw_ok and not audit_errors,(name,native,moved,expected,audit_errors)
        if name in RUNTIME: print("RUNTIME_NEGATIVE_NOT_CP",name,native,flush=True)
def main():
    cli,cp39,cp312,inspector,reader=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    selected=set(sys.argv[6:]);assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25";assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    assert set(CASES)==POS|STATIC|RUNTIME
    failed=[]
    for name,files in CASES.items():
        if selected and name not in selected:continue
        try:case(cli,cp39,cp312,inspector,reader,Path.cwd(),name,files)
        except Exception:traceback.print_exc();failed.append(name)
    print("SOURCE_WAVE_FAILURES",failed,flush=True);assert not failed
if __name__=="__main__":main()
