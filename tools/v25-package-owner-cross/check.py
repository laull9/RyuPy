"""Exact v25 cross: accepted old source roles and package sites must remain independent."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import traceback
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TESTS = ROOT / "tests"
STAR = TESTS / "validation/package_flow_receiver_gate"
OWNER = ROOT / "tools/discover-owned-physical24"
sys.path.insert(0, str(STAR))
import probe
from hard_pe import registrations, callarg, hard_read_store
from package_pe import reject_package_receipt

cli, cp39, receiver_pe, reader, proof = map(lambda p: Path(p).resolve(), sys.argv[1:6])
runtime_sha = sys.argv[6]
assert sys.version_info[:3] == (3,12,13)
assert subprocess.check_output([cp39,"-V"]).strip() == b"Python 3.9.25"
assert subprocess.check_output(["dotnet","--version"]).strip() == b"10.0.404"
assert len(runtime_sha)==64
proof.mkdir(parents=True,exist_ok=True)
env = {k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
base_run=probe.run

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def pe_json(pe, label, phase):
    data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
    assert data["Sha256"].lower() == sha(pe)
    path=proof / label / (phase+".pe.json")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False))
    return data

def no_sites(pe,label,phase):
    data=pe_json(pe,label,phase)
    reject_package_receipt(data)
    print("V25_NO_PACKAGE_AUTHORITY",label,phase,data["Sha256"],flush=True)
    return data

def aot_inputs(dest,label):
    attempt,=(dest/"entry.build").glob("attempt-*")
    attempt=attempt.resolve(strict=True)
    project,=attempt.rglob("Host.csproj")
    host=project.parent; xml=ET.parse(project)
    name=xml.findtext("./PropertyGroup/AssemblyName") or ""
    assert name.startswith("RyuPyAotHost_") and xml.findtext("./PropertyGroup/PublishAot")=="true"
    refs=xml.findall("./ItemGroup/Reference/HintPath")
    targets={Path(n.text).name:Path(n.text).resolve(strict=True) for n in refs}
    assert len(refs)==2 and set(targets)=={"entry.dll","RyuPy.Runtime.dll"}
    assert all(p.is_relative_to(attempt) for p in targets.values())
    assert sha(targets["RyuPy.Runtime.dll"])==runtime_sha
    rsp,=attempt.rglob("*.ilc.rsp")
    host_dll=name+".dll"; actual={}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg=line.strip(); is_ref=arg.startswith("-r:")
        candidate=Path(arg.removeprefix("-r:").strip('"')); key=candidate.name
        assert key.lower()!="ryupy.cpython.dll" and "libpython" not in key.lower()
        if key not in targets and key!=host_dll: continue
        assert key not in actual and is_ref==(key in targets)
        path=(host/candidate).resolve(strict=True)
        assert path.is_relative_to(attempt)
        if key in targets: assert sha(path)==sha(targets[key])
        actual[key]={"relative":str(path.relative_to(attempt)),"sha256":sha(path)}
    assert actual.keys()=={*targets,host_dll}
    assert (host/"sdk.version").read_text(encoding="utf-8-sig").strip()=="10.0.404"
    dist=dest/"entry.dist"; assert sha(dist/"entry")==sha(host.parent/"publish"/name)
    manifest=(dist/"ryupy-artifact.json").read_bytes()
    path=proof/label; path.mkdir(exist_ok=True,parents=True)
    (path/"manifest.json").write_bytes(manifest)
    report={"inputs":actual,"rsp_sha":sha(rsp),"sdk":"10.0.404","inner_elf":sha(dist/"entry")}
    (path/"ilc.json").write_text(json.dumps(report,sort_keys=True))
    print("V25_ACTUAL_ILC",label,report,flush=True)
    return targets["entry.dll"]

def pic_run(command,work,run_env=None):
    result=base_run(command,work,run_env)
    for pic in ("0","1"):
        observed=base_run(command,work,dict(env if run_env is None else run_env,RYUPY_PIC=pic))
        assert observed==result,(command,pic,result,observed)
        print("V25_REAL_PIC",pic,repr(observed),flush=True)
    return result

def package_case(name):
    # Exact earlier physical fixture and permanent product source independently match.
    files=probe.CASES[name]
    for path,body in files.items():
        actual=TESTS/"cases/package_flow_receiver"/name/path
        assert actual.read_bytes()==body.encode(),(name,path)
    original_inspect=probe.inspect
    def inspect(pe,star_reader,raw_reader,w,case,phase,src):
        pe_json(pe,"package_"+name,phase)
        original_inspect(pe,star_reader,raw_reader,w,case,phase,src)
    def run(command,w,run_env=None):
        cmd=list(map(str,command))
        if cmd[:3]==[str(cli),"--native","run"]:
            return pic_run(command,w,run_env)
        result=base_run(command,w,run_env)
        if cmd[:3]==[str(cli),"--native","build"] and "--onefile" in cmd and result[0]==0:
            aot_inputs(Path(cmd[cmd.index("-o")+1]),"package_"+name)
        return result
    probe.inspect=inspect; probe.run=run
    try: assert probe.case(cli,cp39,Path(sys.executable),receiver_pe,reader,name,files)=="native_cp_equal"
    finally: probe.inspect=original_inspect;probe.run=base_run

def recover_roles():
    ns=runpy.run_path(str(OWNER/"check.py")); g=ns["check"].__globals__
    original=g["verify_register"]
    def register(pe,manifest,label,names):
        original(pe,manifest,label,names);no_sites(pe,label,"aot")
    g["verify_register"]=register
    fixture=TESTS/"fixtures/native_discovered_owner_flow"
    files={n:(fixture/n).read_bytes() for n in ("origin.py","relay.py","ledger.py","typed.py")}
    source=(fixture/"success.py").read_text()
    for label,flags in [
        ("owned_cells_discovered_success",["--discover-owned-closures"]),
        ("owned_cells_flow_manual_success",["--instance-module","origin","--instance-owned-closures"]),
    ]:
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);entry=root/"entry.py";entry.write_text(source)
            for n,body in files.items():
                (root/n).write_bytes(body)
                print("V25_OWNER_SOURCE",label,n,sha(root/n),flush=True)
            oracle=[base_run([p,"-BS",entry],root,env) for p in (cp39,sys.executable)]
            assert oracle[0]==oracle[1] and oracle[0][0]==0 and not oracle[0][2],(label,oracle)
            print("V25_CP_OWNER",label,repr(oracle),flush=True)
            actual=pic_run([cli,"--native","run",entry,*flags],root,env)
            assert actual==oracle[0],(label,actual,oracle)
            jitpe=root/"__pycache__/entry/internal/entry.dll"
            if not jitpe.is_file():
                found=list((root/"__pycache__").rglob("entry.dll"))
                assert len(found)==1,(label,found)
                jitpe=found[0]
            from hard_pe import instance_owner
            instance_owner(no_sites(jitpe,label,"jit"),"origin")
        g["check"](label,cli,oracle[0][1],runtime_sha,files,source,cp39,verify_jit=False,flags_extra=flags)
    print("V25_DISCOVERY_AND_MANUAL_ORIGINAL_REAL_CELL_OWNERS",flush=True)

def old_legacy_boundary():
    ns=runpy.run_path(str(OWNER/"old_boundaries.py"))
    g=ns["g"]; original=g["verify_register"]
    def register(pe,manifest,label,names):
        original(pe,manifest,label,names);no_sites(pe,label,"aot")
    g["verify_register"]=register
    fixture=TESTS/"fixtures/native_discovered_owner_flow"
    names=("origin.py","relay.py","ledger.py","typed.py")
    files={n:(fixture/n).read_text() for n in names}
    g["trial"]("flow_old_success",cli,cp39,runtime_sha,files,(fixture/"success.py").read_text(),[])
    print("V25_DEFAULT_OWNER_NO_NEW_AUTHORITY",flush=True)

def old_file_roles():
    ns=runpy.run_path(str(OWNER/"cross.py"));g=ns["g"]
    original=g["verify_register"]
    def register(pe,manifest,label,names):
        original(pe,manifest,label,names);no_sites(pe,label,"aot")
    g["verify_register"]=register
    ns["main"](str(cli),str(cp39),runtime_sha)

def explicit_package_graph_refused():
    fixture=TESTS/"fixtures/native_discovered_owner_flow"
    source=(fixture/"success.py").read_bytes()
    package=probe.CASES["attach_slot"]
    for label,flags,reason in [
        ("discover",["--discover-owned-closures"],"显式发现返回函数所有者只接受同根普通硬源码闭图"),
        ("manual",["--instance-module","origin","--instance-owned-closures"],"显式普通嵌套公开cell需要同根硬源码闭图"),
    ]:
        with tempfile.TemporaryDirectory() as d:
            wd=Path(d);names=("origin.py","relay.py","ledger.py","typed.py")
            for n in names:(wd/n).write_bytes((fixture/n).read_bytes())
            for n,body in package.items():
                if n=="entry.py":continue
                p=wd/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_text(body)
            entry=wd/"entry.py";entry.write_bytes(b"import p\n"+source)
            locked={str(x.relative_to(wd)):sha(x) for x in sorted(wd.rglob("*.py"))}
            resource=wd/"resources.json"
            resource.write_text(json.dumps({"schema_version":1,"modules":[{"module":n,"files":[]} for n in ("origin","relay","ledger","typed","p","p.initial","p.leaf")]}))
            cp=[base_run([p,"-BS",entry],wd,env) for p in (cp39,sys.executable)]
            assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2]
            print("V25_MIXED_STAR_CP_ORACLE",label,locked,repr(cp[0]),flush=True)
            for mode,cmd in [
                ("JIT",[cli,"--native","run",entry,*flags]),
                ("AOT",[cli,"--native","build",entry,"--onefile","-o",wd/"out",*flags,"--resources",resource])]:
                result=base_run(cmd,wd,env)
                print("V25_REAL_STAR_OWNER_REFUSAL",label,mode,repr(result),flush=True)
                assert result[0]==1 and not result[1] and b"E0100" in result[2] and reason.encode() in result[2],(label,mode,result)
                assert not list(wd.rglob("entry.dll")) and not list(wd.rglob("*.ilc.rsp"))
                assert not (wd/"out/entry.onefile/entry").exists()
    print("V25_BOTH_EXPLICIT_OWNER_MODES_REJECT_REAL_PACKAGE_STAR_WITHOUT_ARTIFACT",flush=True)

def named_control():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);src=root/"src";src.mkdir()
        entry=src/"entry.py";entry.write_text("from lake import first,child\nprint('named',first,child.x)\n")
        (src/"lake").mkdir();(src/"lake/__init__.py").write_text("first='old'\n")
        (src/"lake/child.py").write_text("import lake\nlake.first='new'\nx=5\n")
        cp=[base_run([p,"-BS",entry],root,env) for p in (cp39,sys.executable)]
        assert cp[0]==cp[1]==(0,b"named new 5\n",b"")
        print("V25_NAMED_CP",cp,flush=True)
        assert pic_run([cli,"--native","run",entry],root,env)==cp[0]
        out=root/"out";built=base_run([cli,"--native","build",entry,"--onefile","-o",out],root,env)
        assert built[0]==0,built
        aot=aot_inputs(out,"named")
        for phase,pe in (("jit",src/"__pycache__/entry/internal/entry.dll"),("aot",aot)):
            data=no_sites(pe,"named",phase);regs,seals,methods=registrations(data)
            assert set(seals)=={"lake","lake.child"}
            assert all(regs[n]["kind"]==(1 if phase=="jit" else 2) for n in seals)
            owner="__main__"; setter=methods[regs[owner]["setter"]]["IL"]
            for key in ("first","child"):
                fields=[setter[i+4]["Arg"] for i,x in enumerate(setter) if x["Op"]=="ldstr" and x["Arg"]==key and i+5<len(setter)
                        and setter[i+1]["Op"]=="call" and "SameName" in str(setter[i+1]["Arg"])
                        and setter[i+2]["Op"] in ("brfalse","brfalse.s") and setter[i+3]["Op"]=="ldarg.2" and setter[i+4]["Op"]=="stsfld" and setter[i+5]["Op"]=="ret"]
                assert len(fields)==1,(key,fields)
                hard_read_store(data,owner,key,fields[0],("named","lake","",key,["first","child"],["first"]))
        bundle=out/"entry.onefile"; exe=bundle/"entry"
        assert list(bundle.iterdir())==[exe] and exe.read_bytes()[:6]==b"\x7fELF\x02\x01"
        moved=root/"moved";moved.mkdir();new=exe.rename(moved/"entry")
        shutil.rmtree(src);shutil.rmtree(out)
        empty=root/"empty";empty.mkdir()
        clean=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(root/"trace"))
        observed=base_run([new],empty,clean);assert observed==cp[0],observed
        traces=[x.read_bytes().lower() for x in root.glob("trace.*")]
        assert sum(b"transferring control:" in x for x in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
        print("V25_NAMED_MOVED",sha(new),len(traces),repr(observed),flush=True)

def main():
    cases={"attach_slot":lambda:package_case("attach_slot"),"retry_owner":lambda:package_case("retry_owner"),
           "metadata_no_conflict":lambda:package_case("metadata_flow_no_conflict"),
           "old_named":named_control,"real_explicit_owner":recover_roles,
           "legacy_default_owner":old_legacy_boundary,"old_annotation_and_alias":old_file_roles,
           "actual_package_star_owner_refusal":explicit_package_graph_refused}
    bad=[]
    for name,operation in cases.items():
        try: operation();print("V25_COMBO_PASS",name,flush=True)
        except Exception: traceback.print_exc();bad.append(name)
    print("V25_COMBO_FAILURES",bad,flush=True);assert not bad

if __name__=="__main__":main()
