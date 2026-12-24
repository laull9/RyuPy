"""v28 exact ingress parity, existing resource authority and v27 no-option preservation."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import traceback
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2];TESTS=ROOT/"tests"
ns=runpy.run_path(str(ROOT/"tools/v27-deletion-combination/check.py"));vg=ns["main"].__globals__
prior=vg["g"];cli,cp39,reader,proof=vg["cli"],vg["cp39"],vg["reader"],vg["proof"]
env=vg["env"];base_run=vg["base_run"];sha=vg["sha"];runtime=prior["runtime_sha"]
sys.path[:0]=[str(TESTS),str(TESTS/"aot")]
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
from hard_pe import registrations,callarg
from package_pe import reject_package_receipt

def strict_inventory(d):
    lay=application_layout(d,require_canonical=True);lay.check_public_root(d/"entry")
    m=json.loads(lay.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    assert lay.entry_kind=="native_aot" and lay.entry_name=="entry"
    paths=check_artifacts(d,m["artifacts"],lay.relative_manifest,allow_omitted=True)
    disk={}
    for p in d.rglob("*"):
        assert not p.is_symlink(),p
        if p.is_file():disk[p.relative_to(d).as_posix()]=p
        else:assert p.is_dir()
    assert set(disk)==set(paths),(set(disk)-set(paths),set(paths)-set(disk))
    roles={a["relative_path"]:a["role"] for a in m["artifacts"]};roles[lay.relative_manifest]="artifact_manifest_self"
    inv={n:{"size":p.stat().st_size,"sha256":sha(p),"role":roles[n]} for n,p in paths.items()}
    assert m["target"]["rid"]=="linux-x64" and m["toolchain"]["sdk_version"]=="10.0.404" and m["kind"]=="ryupy-native-aot-artifact"
    assert not any(Path(n).name=="cpython-provider.json" or "libpython" in n.lower() or Path(n).suffix in (".py",".pyc",".dll") for n in inv)
    assert inv["internal/libe_sqlite3.so"]["role"]=="runtime_native_dependency" and inv["internal/ThirdPartyNotices.sqlite3.txt"]["role"]=="runtime_dependency_license"
    return m,inv,lay.manifest

def stage_inputs(dest,label):
    attempt,=(dest/"entry.build").glob("attempt-*");attempt=attempt.resolve(strict=True)
    project,=attempt.rglob("Host.csproj");host=project.parent;xml=ET.parse(project)
    name=xml.findtext("./PropertyGroup/AssemblyName") or ""
    assert name.startswith("RyuPyAotHost_") and xml.findtext("./PropertyGroup/PublishAot")=="true"
    refs=xml.findall("./ItemGroup/Reference/HintPath")
    targets={Path(n.text).name:Path(n.text).resolve(strict=True) for n in refs}
    assert len(refs)==2 and set(targets)=={"entry.dll","RyuPy.Runtime.dll"} and all(p.is_relative_to(attempt) for p in targets.values())
    assert sha(targets["RyuPy.Runtime.dll"])==runtime
    rsp,=attempt.rglob("*.ilc.rsp");host_dll=name+".dll";actual={}
    for raw in rsp.read_text(encoding="utf-8-sig").splitlines():
        line=raw.strip();is_ref=line.startswith("-r:");candidate=Path(line.removeprefix("-r:").strip('"'));key=candidate.name
        assert key.lower()!="ryupy.cpython.dll" and "libpython" not in key.lower()
        if key not in targets and key!=host_dll:continue
        assert key not in actual and is_ref==(key in targets)
        path=(host/candidate).resolve(strict=True);assert path.is_relative_to(attempt)
        if key in targets:assert sha(path)==sha(targets[key])
        actual[key]={"relative":str(path.relative_to(attempt)),"sha256":sha(path)}
    assert set(actual)=={*targets,host_dll}
    assert (host/"sdk.version").read_text(encoding="utf-8-sig").strip()=="10.0.404"
    dist=dest/"entry.dist";assert sha(dist/"entry")==sha(host.parent/"publish"/name)
    report={"inputs":actual,"rsp_sha":sha(rsp),"inner_elf":sha(dist/"entry")}
    path=proof/label;path.mkdir(exist_ok=True,parents=True);(path/"ilc.json").write_text(json.dumps(report,sort_keys=True))
    print("V28_ACTUAL_ILC",label,report,flush=True)
    return targets["entry.dll"]

def move_directory(dist,dest,report,label):
    image_header(dist/"entry","linux-x64")
    m,inv,_=strict_inventory(dist)
    shutil.move(dist,dest)
    assert strict_inventory(dest)[:2]==(m,inv)
    report.update({"manifest":m,"inventory":inv,"location":str(dest)})
    p=proof/label;p.mkdir(exist_ok=True,parents=True);(p/"before_move.json").write_text(json.dumps(report,sort_keys=True,ensure_ascii=False))

def run_directory(dest,root,report,label):
    cwd=root/(label+"-run");cwd.mkdir();tmp=root/(label+"-tmp");tmp.mkdir();home=cwd/"home";home.mkdir()
    clean=dict(PATH="",HOME=str(home),TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",
               LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(root/(label+"-trace")))
    result=base_run([dest/"entry"],cwd,clean)
    traces=[x.read_bytes() for x in root.glob(label+"-trace.*")]
    assert len(traces)==1 and b"transferring control:" in traces[0] and not re.search(rb"libpython|RyuPy[.]CPython|libcoreclr|libhostfxr",traces[0],re.I) and not list(tmp.iterdir())
    assert strict_inventory(dest)[:2]==(report["manifest"],report["inventory"])
    print("V28_REAL_MOVED_STANDALONE",label,"loader_count",len(traces),"sha",hashlib.sha256(traces[0]).hexdigest(),repr(result),flush=True)
    return result

def request(src,modules):
    path=src/"resources.json";path.write_text(json.dumps({"schema_version":1,"modules":[{"module":n,"files":files} for n,files in modules]}))
    return path
def commands(src,path,flags=()):
    entry=src/"entry.py"
    return {"legacy":[cli,"--native","build",entry,"--aot","--resources",path,*flags],
            "direct":[cli,"--native",entry,"--standalone","--resources",path,*flags]}
def declared_scope(manifest):
    return {k:manifest.get(k) for k in ("module_locations","resources","scope","default_source_plan")}
def assert_data(m,inv,owner,filename,data):
    rows=[r for r in m["resources"] if r["relative_path"].endswith("/"+filename)]
    assert len(rows)==1,rows
    r=rows[0];record=inv[r["relative_path"]]
    assert record["role"]=="declared_resource" and record["size"]==len(data) and record["sha256"]==hashlib.sha256(data).hexdigest()
    loc=[l for l in m["module_locations"] if l["module_id"] in r["consumer_module_ids"]]
    assert len(loc)==1 and loc[0]["module_name"]==owner,(r,loc)
    print("V28_ACTUAL_DECLARED_OWNER",owner,filename,record,loc,flush=True)
def pe_no_new(data):
    reject_package_receipt(data)
    return registrations(data)
def old_first_diagnostic(result):
    line=re.search(rb"(?m)^\[E\d{4}\] Error:[^\r\n]+",result[2])
    return line.group(0) if line else None

def ordinary_pair(case,files,modules,extra_files,check,cp_required):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);src=root/"source";src.mkdir();entry=src/"entry.py"
        vg["write_graph"](src,files)
        for n,data in extra_files.items():
            p=src/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(data)
        oracle=vg["cp_result"](src,entry,files)
        path=request(src,modules);moves=[];errors=[]
        for mode,cmd in commands(src,path).items():
            out=root/(mode+"-build");built=base_run([*cmd,"-o",out],src,env)
            print("V28_EXPLICIT_BUILD",case,mode,repr(built),flush=True)
            if built[0]!=0:
                assert not list(out.rglob("entry.dll")) and not list(out.rglob("*.ilc.rsp")) and not (out/"entry.dist/entry").exists()
                errors.append((mode,old_first_diagnostic(built)));continue
            label=case+"_"+mode;pe=stage_inputs(out,label);data=vg["original_pe"](pe,label,"aot")
            manifest,inv,mpath=strict_inventory(out/"entry.dist")
            check(pe,data,src,manifest,inv,mode)
            report={"authority":declared_scope(manifest),"modules":manifest["modules"],"pe_sha":data["Sha256"],"methods":data["Methods"]}
            dest=root/(mode+"-moved");move_directory(out/"entry.dist",dest,report,label)
            moves.append((mode,dest,report,out))
        if errors:
            assert not cp_required and not moves and len(errors)==2 and errors[0][1]==errors[1][1] and errors[0][1],(case,errors,moves)
            print("V28_OLD_AND_NEW_SAME_EXPLICIT_REFUSAL_NOT_CP",case,errors,flush=True)
            return
        assert len(moves)==2
        assert moves[0][2]["authority"]==moves[1][2]["authority"],(case,[m[2]["authority"] for m in moves])
        assert moves[0][2]["modules"]==moves[1][2]["modules"],case
        # Same actual compiler ingress should have identical resolved application methods, not just same stdout.
        assert moves[0][2]["methods"]==moves[1][2]["methods"],case
        assert all((src/n).read_bytes()==body.encode() for n,body in files.items())
        assert all((src/n).read_bytes()==data for n,data in extra_files.items())
        shutil.rmtree(src)
        for _,_,_,out in moves:shutil.rmtree(out)
        observations=[run_directory(dest,root,report,case+"_"+mode) for mode,dest,report,_ in moves]
        assert observations[0]==observations[1],(case,observations)
        if cp_required:assert observations[0]==oracle,(case,oracle,observations)
        print("V28_INGRESS_EXACT_PARITY",case,"resolved_PE_equal=True","old_and_new_CP_equal",observations[0]==oracle,repr(observations[0]),flush=True)

def explicit_deletion():
    c=vg["dn"]["CASES"]["straight_reinsert"];files=c["files"]
    vg["lock_case"](files,TESTS/"cases/ordinary_deletion_flow/straight_reinsert")
    marker=b"ordinary-deletion-declared-data\x00\x03"
    def check(pe,data,src,m,inv,mode):
        vg["dn"]["actual_pe"](pe,reader,src,"ILC","straight_reinsert")
        regs,seals,_=pe_no_new(data)
        assert regs["leaf"]["kind"]==2 and not seals and not any(callarg(i,"RegisterInstanceSourceLocated") for x in data["Methods"] for i in x["IL"])
        assert_data(m,inv,"leaf","marker.dat",marker)
    ordinary_pair("deletion_explicit",files,[("leaf",["marker.dat"])],{"marker.dat":marker},check,True)

def explicit_hard_named():
    files={"entry.py":"from lake import first,child\nprint('named',first,child.x)\n","lake/__init__.py":"first='old'\n","lake/child.py":"import lake\nlake.first='new'\nx=5\n"}
    marker=b"lake-declared-resource\x00\x04"
    def check(pe,data,src,m,inv,mode):
        regs,seals,methods=pe_no_new(data);assert not seals and regs["lake"]["kind"]==regs["lake.child"]["kind"]==2
        assert not any(callarg(i,op) for x in data["Methods"] for i in x["IL"] for op in ("PrepareHardNamedFromList","PrepareHardRelativeFromList","ReadHardNamedFromList","OpenDeletionFlowStar","ImportDeletionFlowStar","RecordDeletionFlowStar"))
        assert_data(m,inv,"lake","marker.dat",marker)
        print("V28_EXPLICIT_HARD_SCOPE_NO_NAMED_STAMP",mode,regs,flush=True)
    ordinary_pair("hard_named_explicit",files,[("lake",["marker.dat"]),("lake.child",[])],{"lake/marker.dat":marker},check,False)

def explicit_package_combined_refusal():
    deep=vg["cn"]["CASES"]["deep"]["files"]["entry.py"]
    deletion=vg["dn"]["CASES"]["straight_reinsert"]["files"]
    pkg=prior["probe"].CASES["attach_slot"]
    files={n:b for n,b in pkg.items() if n!="entry.py"}
    files.update({"leaf.py":deletion["leaf.py"],"reader.py":deletion["entry.py"],
                  "lake/__init__.py":"first='old'\n","lake/child.py":"import lake\nlake.first='new'\nx=5\n",
                  "entry.py":deep+"\nimport reader\n"+pkg["entry.py"]+"from lake import first,child\nprint('named',first,child.x)\n"})
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);src=root/"source";src.mkdir()
        vg["write_graph"](src,files);vg["cp_result"](src,src/"entry.py",files)
        path=request(src,[(n,[]) for n in sorted(vg["cn"]["expected_modules"](files)-{"__main__"})])
        errors=[]
        for mode,cmd in commands(src,path).items():
            out=root/(mode+"-build");r=base_run([*cmd,"-o",out],src,env)
            print("V28_PACKAGE_CONFLICT",mode,repr(r),flush=True)
            assert r[0]==1 and not r[1] and b"E0100" in r[2] and b"p/__init__.py" in r[2]
            assert not list(out.rglob("entry.dll")) and not list(out.rglob("*.ilc.rsp")) and not (out/"entry.dist/entry").exists()
            errors.append(old_first_diagnostic(r))
        assert errors[0]==errors[1] and errors[0]
        print("V28_SAME_OLD_EXPLICIT_PACKAGE_REFUSAL",errors[0],flush=True)

def explicit_owner_conflict():
    fixture=TESTS/"fixtures/native_discovered_owner_flow"
    files={n:(fixture/n).read_text() for n in ("origin.py","relay.py","ledger.py","typed.py")}
    files["entry.py"]=(fixture/"success.py").read_text()
    checker=runpy.run_path(str(ROOT/"tools/discover-owned-physical24/check.py"))
    for label,flags in [("manual",["--instance-module","origin","--instance-owned-closures"]),("discover",["--discover-owned-closures"])]:
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"source";src.mkdir();vg["write_graph"](src,files)
            cp=vg["cp_result"](src,src/"entry.py",files)
            names=set(vg["cn"]["expected_modules"](files));path=request(src,[(n,[]) for n in sorted(names-{"__main__"})])
            arms=commands(src,path,flags)
            bad=root/"direct-build";r=base_run([*arms["direct"],"-o",bad],src,env)
            print("V28_DIRECT_OWNER_CLI_REFUSED",label,repr(r),flush=True)
            assert r[0]!=0 and not r[1] and "--resources 应用入口仅支持普通显式".encode() in r[2] and not bad.exists()
            out=root/"legacy-build";r=base_run([*arms["legacy"],"-o",out],src,env)
            print("V28_LEGACY_OWNER_BUILD",label,repr(r),flush=True);assert r[0]==0,r
            tag="owner_legacy_"+label;pe=stage_inputs(out,tag);data=prior["no_sites"](pe,tag,"aot");vg["no_delete"](data,tag,"aot")
            m,inv,mpath=strict_inventory(out/"entry.dist")
            verify_label="owned_cells_flow_manual_success" if label=="manual" else "owned_cells_discovered_success"
            checker["verify_register"](pe,mpath,verify_label,names)
            report={"authority":declared_scope(m),"pe_sha":data["Sha256"]};dest=root/"legacy-moved"
            move_directory(out/"entry.dist",dest,report,tag);shutil.rmtree(src);shutil.rmtree(out)
            actual=run_directory(dest,root,report,tag);assert actual==cp,(label,actual,cp)
            print("V28_LEGACY_EXPLICIT_OWNER_PRESERVED_DIRECT_DENIED",label,flush=True)

def main():
    groups={"v27_no_option_combo":vg["combined"],"deletion_explicit_pair":explicit_deletion,
            "hard_named_explicit_pair":explicit_hard_named,"package_conflict":explicit_package_combined_refusal,
            "owner_conflict":explicit_owner_conflict}
    bad=[]
    for label,fn in groups.items():
        try:fn();print("V28_CROSS_PASS",label,flush=True)
        except Exception:traceback.print_exc();bad.append(label)
    print("V28_CROSS_FAILURES",bad,flush=True);assert not bad

if __name__=="__main__":main()
