"""v27 actual deletion-source and existing package/entry/owner authority cross."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1];TESTS=ROOT/"tests"
OLD=ROOT/"tools/v25-package-owner-cross/check.py"
D=TESTS/"validation/deletion_flow_physical/check.py"
C=ROOT/"tools/v26-entry-combination/check.py"
ns=runpy.run_path(str(OLD));g=ns["main"].__globals__
dn=runpy.run_path(str(D));cn=runpy.run_path(str(C))
cli,cp39,reader,receiver,proof=g["cli"],g["cp39"],g["reader"],g["receiver_pe"],g["proof"]
base_run,pic_run,env,sha,aot_inputs=g["base_run"],g["pic_run"],g["env"],g["sha"],g["aot_inputs"]
from hard_pe import registrations,callarg,hard_read_store
from package_pe import audit_package_sites,reject_package_receipt
from slot_pe import check_slot

original_pe=g["pe_json"]
def no_delete(data,label,phase):
    assert not [(m["Name"],i["Arg"]) for m in data["Methods"] for i in m["IL"] if
                any(callarg(i,op) for op in ("OpenDeletionFlowStar","ImportDeletionFlowStar","RecordDeletionFlowStar"))],(label,phase)
def isolated_pe(pe,label,phase):
    data=original_pe(pe,label,phase)
    if not label.startswith(("del_","combined")):no_delete(data,label,phase)
    return data
g["pe_json"]=isolated_pe

def lock_case(files,folder):
    for n,body in files.items():
        assert (folder/n).read_bytes()==body.encode(),(folder,n)

def write_graph(src,files):
    for n,body in files.items():
        p=src/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_text(body,encoding="utf-8")
    print("V27_ACTUAL_SOURCE_HASHES",{n:sha(src/n) for n in sorted(files)},flush=True)

def cp_result(src,entry,files):
    cp=[base_run([p,"-BS",entry],src,env) for p in (cp39,sys.executable)]
    assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],cp
    print("V27_DUAL_CP",repr(cp[0]),flush=True)
    return cp[0]

def cp_order(src,entry,expected,target):
    code="import sys,runpy,json; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2]); m=sys.modules.get('leaf'); print('CP_ONLY_ORDER',json.dumps(None if m is None else [k for k in m.__dict__ if not k.startswith('_')]))"
    rows=[base_run([p,"-BS","-c",code,src,entry],src,env) for p in (cp39,sys.executable)]
    assert rows[0]==rows[1] and rows[0][0]==0 and not rows[0][2]
    out=rows[0][1];assert out.startswith(target[1]+b"CP_ONLY_ORDER "),rows
    actual=json.loads(out[len(target[1]):].split(maxsplit=1)[1])
    assert actual==expected,(actual,expected)
    print("V27_REAL_CP_NAMESPACE_ORDER",actual,flush=True)

def moved(root,src,out,expected,label):
    dist=out/"entry.dist"
    assert not [p for p in dist.rglob("*") if p.is_file() and (p.suffix in (".py",".pyc") or "libpython" in p.name.lower() or p.name=="cpython-provider.json")]
    bundle=out/"entry.onefile";exe=bundle/"entry"
    assert list(bundle.iterdir())==[exe] and exe.read_bytes()[:6]==b"\x7fELF\x02\x01"
    delivery=root/"搬迁";delivery.mkdir();new=exe.rename(delivery/"entry");before=sha(new)
    shutil.rmtree(src);shutil.rmtree(out)
    assert not src.exists() and not out.exists() and list(delivery.iterdir())==[new]
    cwd=root/"empty";cwd.mkdir()
    clean=dict(PATH="",HOME=str(cwd),TMPDIR=str(cwd),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(root/"trace"))
    observed=base_run([new],cwd,clean);assert observed==expected and sha(new)==before,observed
    traces=[p.read_bytes().lower() for p in root.glob("trace.*")]
    assert sum(b"transferring control:" in t for t in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(cwd.iterdir())
    print("V27_REAL_MOVED",label,before,len(traces),repr(observed),flush=True)

def jit_pe(src):
    p=src/"__pycache__/entry/internal/entry.dll"
    assert p.is_file(),p
    return p

def run_positive(label,files,inspect,order=None):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);src=root/"source";src.mkdir();entry=src/"entry.py"
        write_graph(src,files);expected=cp_result(src,entry,files)
        if order is not None:cp_order(src,entry,order,expected)
        assert pic_run([cli,"--native","run",entry],src,env)==expected
        actual=jit_pe(src);data=original_pe(actual,label,"jit")
        inspect(actual,data,src,"JIT",None)
        out=root/"out";built=base_run([cli,"--native","build",entry,"--onefile","-o",out],src,env)
        print("V27_ACTUAL_BUILD",label,built,flush=True);assert built[0]==0,built
        aot=aot_inputs(out,label);ad=original_pe(aot,label,"aot")
        inspect(aot,ad,src,"ILC",out/"entry.dist/ryupy-artifact.json")
        assert all((src/n).read_bytes()==body.encode() for n,body in files.items())
        moved(root,src,out,expected,label)

def del_case(name):
    c=dn["CASES"][name];files=c["files"]
    lock_case(files,TESTS/"cases/ordinary_deletion_flow"/name)
    def inspect(pe,data,src,phase,manifest):
        dn["actual_pe"](pe,reader,src,phase,name);reject_package_receipt(data)
        if name in dn["OLD"]: no_delete(data,name,phase)
    run_positive("del_"+name,files,inspect,c["order"])

def named_pe(data,phase):
    regs,seals,methods=registrations(data);owner="__main__"
    assert {"lake","lake.child"}<=set(seals)
    assert all(regs[n]["kind"]==(1 if phase=="JIT" else 2) for n in ("lake","lake.child"))
    setter=methods[regs[owner]["setter"]]["IL"]
    for key in ("first","child"):
        fields=[setter[i+4]["Arg"] for i,x in enumerate(setter) if x["Op"]=="ldstr" and x["Arg"]==key and i+5<len(setter)
                and setter[i+1]["Op"]=="call" and "SameName" in str(setter[i+1]["Arg"])
                and setter[i+2]["Op"] in ("brfalse","brfalse.s") and setter[i+3]["Op"]=="ldarg.2" and setter[i+4]["Op"]=="stsfld" and setter[i+5]["Op"]=="ret"]
        assert len(fields)==1,(key,fields)
        hard_read_store(data,owner,key,fields[0],("named","lake","",key,["first","child"],["first"]))

def combined():
    base=cn["CASES"]["deep"]["files"]["entry.py"]
    assert base.encode()==(TESTS/"e2e/phase3/m3_11_ordinary_mi_entry_deep.py").read_bytes()
    deletion=dn["CASES"]["straight_reinsert"];lock_case(deletion["files"],TESTS/"cases/ordinary_deletion_flow/straight_reinsert")
    pkg=g["probe"].CASES["attach_slot"];lock_case(pkg,TESTS/"cases/package_flow_receiver/attach_slot")
    files={n:body for n,body in pkg.items() if n!="entry.py"}
    files.update({"leaf.py":deletion["files"]["leaf.py"],"reader.py":deletion["files"]["entry.py"],
                  "lake/__init__.py":"first='old'\n","lake/child.py":"import lake\nlake.first='new'\nx=5\n",
                  "entry.py":base+"\nimport reader\n"+pkg["entry.py"]+"from lake import first,child\nprint('named',first,child.x)\n"})
    def inspect(pe,data,src,phase,manifest):
        dn["actual_pe"](pe,reader,src,phase,"straight_reinsert")
        regs,seals,methods=registrations(data)
        assert regs["leaf"]["kind"]==regs["reader"]["kind"]==(1 if phase=="JIT" else 0),(phase,regs["leaf"],regs["reader"])
        assert set(regs)==cn["expected_modules"](files),(phase,regs)
        assert not any(callarg(i,"RegisterInstanceSourceLocated") for m in data["Methods"] for i in m["IL"])
        assert "leaf" not in seals and "reader" not in seals
        rows=[line.split() for line in subprocess.check_output(["dotnet",receiver,pe],cwd=src).decode().splitlines()]
        # The previous inspector knows old flow/hidden/annotation, not the new deletion opener.
        # Every excluded line is the already independently authenticated real deletion owner's RecordFlowStar.
        leaf=[r for r in rows if r[:2]==["RECORD","leaf"]]
        writes=[i for i in methods[regs["leaf"]["init"]]["IL"] if callarg(i,"RecordFlowStar")]
        assert len(leaf)==len(writes) and leaf and all(r[3].endswith(":"+regs["leaf"]["init"].split("::")[1].split("[")[0]) for r in leaf),(leaf,writes)
        old=[r for r in rows if r[:2]!=["RECORD","leaf"]]
        audit_package_sites(data,old,g["probe"].PACKAGE_SITES["attach_slot"],files,phase)
        check_slot(pe,reader,*g["probe"].SLOTS["attach_slot"])
        named_pe(data,phase)
        live=[m["IL"][j-1]["Arg"] for m in data["Methods"] for j,i in enumerate(m["IL"])
              if j and callarg(i,"PrepareSiblingClass","PyOps") and m["IL"][j-1]["Op"]=="ldstr"
              and isinstance(m["IL"][j-1]["Arg"],str) and m["IL"][j-1]["Arg"].startswith("@linked:@live:__main__#")]
        if phase=="JIT":assert not live,live
        else:
            cn["verify_register"](pe,manifest,"new-deep",cn["expected_modules"](files))
            assert len(live)==7,live
        print("V27_REAL_DISJOINT_AUTHORITY_CLASSES",phase,live,flush=True)
    run_positive("combined",files,inspect,deletion["order"])

def refusal(label,files,jit_ok=False,msg=None,flags=(),owner_mode=False):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);src=root/"source";src.mkdir();entry=src/"entry.py";out=root/"out"
        write_graph(src,files);expected=cp_result(src,entry,files)
        j=base_run([cli,"--native","run",entry,*flags],src,env)
        print("V27_REAL_REFUSAL",label,"JIT",repr(j),flush=True)
        if jit_ok:
            assert j==expected,(label,j,expected)
            data=original_pe(jit_pe(src),label,"jit")
            assert not any(i["Op"]=="ldstr" and isinstance(i["Arg"],str) and i["Arg"].startswith("@linked:@live:__main__#") for m in data["Methods"] for i in m["IL"])
            if label=="entry_direct_deletion":dn["actual_pe"](jit_pe(src),reader,src,"JIT","straight_reinsert")
            else:no_delete(data,label,"jit")
            reject_package_receipt(data)
        else:
            assert j[0]==1 and not j[1] and b"E0100" in j[2] and (not msg or msg.encode() in j[2]),(label,j)
            assert not list(src.rglob("entry.dll")) and not list(src.rglob("*.ilc.rsp"))
        extra=list(flags)
        if owner_mode:
            resource=src/"resources.json";modules=sorted(n for n in cn["expected_modules"](files) if n!="__main__")
            resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":n,"files":[]} for n in modules]}))
            extra.extend(["--resources",resource])
        a=base_run([cli,"--native","build",entry,"--onefile","-o",out,*extra],src,env)
        print("V27_REAL_REFUSAL",label,"AOT",repr(a),flush=True)
        assert a[0]==1 and not a[1] and b"E0100" in a[2] and (not msg or msg.encode() in a[2]),(label,a)
        assert not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll")) and not list(out.rglob("entry.onefile/entry"))
        print("V27_NO_AOT_PE_ILC_LAUNCHER",label,flush=True)

def negatives():
    leaf=dn["CASES"]["straight_reinsert"]["files"]["leaf.py"]
    c3=cn["CASES"]["deep"]["files"]["entry.py"]
    direct={"entry.py":c3+"\n"+dn["CASES"]["straight_reinsert"]["files"]["entry.py"],"leaf.py":leaf}
    msg="普通多继承C3当前仅支持Legacy JIT"
    fixture=TESTS/"fixtures/native_discovered_owner_flow"
    files={n:(fixture/n).read_text() for n in ("origin.py","relay.py","ledger.py","typed.py")}
    files.update({"leaf.py":leaf,"entry.py":(fixture/"success.py").read_text()+"\nfrom leaf import *\nprint(alpha,beta)\n"})
    controls=[
        ("entry_direct_deletion",direct,True,msg),
        ("entry_old_star_class_alias",cn["CASES"]["star_class_alias"]["files"],True,msg),
        ("package_leaf_deletion",{"entry.py":"import p\nprint(p.alpha,p.beta)\n","p/__init__.py":"from .leaf import *\n","p/leaf.py":leaf}),
        ("package_receiver_deletion",{"entry.py":"import p\nprint(p.alpha,p.beta)\n","p/__init__.py":"from leaf import *\n","leaf.py":leaf}),
        ("same_alias_slot",{"entry.py":"from initial import value as alpha\nfrom leaf import *\nprint(alpha,beta)\n","initial.py":"value=['before']\n","leaf.py":leaf}),
        ("source_relay",{"entry.py":"from relay import *\nprint(alpha,beta)\n","relay.py":"from leaf import *\n","leaf.py":leaf}),
        ("static_deleted_callable",dn["CASES"]["callable_static_guard"]["files"]),
        ("discovered_owner_star",files,False,"显式发现返回函数所有者只接受同根普通硬源码闭图",["--discover-owned-closures"],True),
        ("manual_owner_star",files,False,"显式普通嵌套公开cell需要同根硬源码闭图",["--instance-module","origin","--instance-owned-closures"],True),
    ]
    bad=[]
    for args in controls:
        try:refusal(*args)
        except Exception:traceback.print_exc();bad.append(args[0])
    print('V27_NEGATIVE_FAILURES',bad,flush=True);assert not bad

def preserved_roles():
    ns=runpy.run_path(str(ROOT/"tools/discover-owned-physical24/cross.py"));gg=ns["g"]
    original=gg["verify_register"]
    def register(pe,manifest,label,names):
        original(pe,manifest,label,names);data=isolated_pe(pe,label,"aot");reject_package_receipt(data)
    gg["verify_register"]=register
    fixture=TESTS/"fixtures/native_discovered_owner_flow"
    alias=TESTS/"cases/flow_alias/ordinary_flow_alias"
    common={n:(fixture/n).read_text() for n in ("origin.py","relay.py","ledger.py","typed.py")}
    gg["trial"]("flow_discover_annotation_hidden_consumer",cli,cp39,g["runtime_sha"],{**common,"annotation_hidden.py":(fixture/"annotation_hidden.py").read_text()},(fixture/"annotation_hidden_consumer.py").read_text(),["--discover-owned-closures"])
    gg["trial"]("flow_old_alias",cli,cp39,g["runtime_sha"],{n:(alias/n).read_text() for n in ("initial.py","origin.py")},(alias/"entry.py").read_text(),[])
    seen=ns["main"].__globals__["seen"]
    assert seen=={n:{"CP312","CP39","JIT","OneFile","audit"} for n in ("annotation_hidden_consumer","alias")},seen
    print("V27_OLD_ALIAS_AND_ANNOTATION_PRESERVED",seen,flush=True)

def main():
    cases={"combined":combined,"cold_retry":lambda:del_case("cold_retry"),"explicit_old":lambda:del_case("explicit_old"),
           "private_old_flow":lambda:del_case("private_old_flow"),
           "package_retry_owner":lambda:g["package_case"]("retry_owner"),
           "explicit_owner_controls":g["recover_roles"],"legacy_owner":g["old_legacy_boundary"],"ordinary_roles":preserved_roles,"negative_controls":negatives}
    bad=[]
    for label,test in cases.items():
        try:test();print("V27_CROSS_PASS",label,flush=True)
        except Exception:traceback.print_exc();bad.append(label)
    print("V27_CROSS_FAILURES",bad,flush=True);assert not bad

if __name__=="__main__":main()
