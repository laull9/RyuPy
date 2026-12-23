"""NX full-package linked/template A/B. Outside repo. -ISB CPython 3.12.13 Linux x64."""
import sys, subprocess, os, json, shutil, hashlib, re, traceback
from pathlib import Path
ROOT, ARCH, OUT = [Path(x).resolve() for x in sys.argv[1:4]]
CHECK = sys.argv[4:] == ["--oracle"]
assert CHECK or sys.argv[4:] == []
assert __debug__ and sys.version_info[:3] == (3,12,13)
sys.path.insert(0,str(ROOT / "tests"))
from fetch_projects import extract
from project_gate_contract import audit_sources, load_inputs
from run_projects_onefile import run_case, host_rid, candidate_identity
assert host_rid()=="linux-x64"
rev="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
digest=lambda b:hashlib.sha256(b).hexdigest()
assert ARCH.name=="networkx-3.3.tar.gz"
assert digest(ARCH.read_bytes())=="0c127d8b2f4865f59ae9cb8aafcd60b5c70f3241ebd66f7defad7c4ab90126c9"
assert not OUT.is_relative_to(ROOT)
OUT.mkdir()
[project]=[p for p in load_inputs(ROOT)[1] if p["id"]=="networkx"]
entry=ROOT/"tests/projects"/project["entry"]
assert digest(entry.read_bytes())=="c3f37c255021e8236cbec71132ce2b09bcc2899c7cf18e5f52a91762271eb658"
store=OUT/"inputs"
(store/"_dist").mkdir(parents=True)
shutil.copyfile(ARCH,store/"_dist"/ARCH.name)
extract(store/"_dist"/ARCH.name,store/"networkx-3.3")
files,[path]=audit_sources(ROOT,store,[project])
env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR") if k in os.environ}
env.update(LC_ALL="C.UTF-8",NO_COLOR="1",MSBUILDDISABLENODEREUSE="1",DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1",UseSharedCompilation="false")
def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
cp=subprocess.run([sys.executable,"-SB",entry],cwd=OUT,env=dict(env,PYTHONPATH=path,PYTHONHASHSEED="0",PYTHON_COLORS="0"),capture_output=True,check=True,timeout=60)
assert not cp.stderr and digest(cp.stdout)=='545e92bed156bbaf5ee36d9477441c7c734d03fc6f44017d5f642e878a5961b6'
observer=r"""
import sys,os,json,runpy
root,entry,out=sys.argv[1:]
assert "networkx" not in sys.modules
sys.path.insert(0,root)
events=[]
callsites=[]
watch={"Graph","MultiGraph","DiGraph","MultiDiGraph","NodeView","OutEdgeView","AtlasView","NetworkXConfig"}
def profile(frame,event,arg):
    c=frame.f_code
    if event=="call" and c.co_name in watch|{"<module>"} and c.co_filename.startswith(root+"/networkx/"):
        events.append([os.path.relpath(c.co_filename,root),c.co_name,c.co_firstlineno])
    elif event=="c_call" and getattr(arg,"__name__",None) in ("compile","exec") and c.co_filename.endswith("/networkx/utils/decorators.py"):
        events.append(["networkx/utils/decorators.py",arg.__name__,frame.f_lineno])
        caller=frame.f_back
        while caller is not None and caller.f_code.co_filename!=entry:
            caller=caller.f_back
        callsites.append([arg.__name__,frame.f_lineno,caller.f_lineno if caller else None])
sys.setprofile(profile)
runpy.run_path(entry,run_name="__main__")
sys.setprofile(None)
for name,mod in sys.modules.items():
    if name=="networkx" or name.startswith("networkx."):
        assert mod.__file__.startswith(root+"/networkx/"),name
with open(out,"w") as f: json.dump({"events":events,"entry_callsites":callsites},f)
"""
trace=OUT/"cp_import_order.json"
q=subprocess.run([sys.executable,"-ISB","-c",observer,path,entry,trace],cwd=OUT,env=env,capture_output=True,check=True,timeout=60)
assert (cp.stdout,cp.stderr)==(q.stdout,q.stderr)
witness=json.loads(trace.read_text())
events=witness["events"]
audit_sources(ROOT,store,[project])
report={"entry_callsites":witness["entry_callsites"],"oracle_only":CHECK,"archive_files":len(files["networkx==3.3"]["files"]),"cp_stdout_sha256":digest(cp.stdout),"cp_module_entries":sum(k=="<module>" for _,k,_ in events),"cp_only_first_events":list(dict.fromkeys(f"{i+1}:{p}:{n}:{k}" for i,(p,k,n) in enumerate(events) if k!="<module>" and not any(e[1]==k for e in events[:i]))),"arms":{}}
assert report["archive_files"] == 878
assert report["entry_callsites"] == [["compile",916,8],["exec",917,8]] * 2
assert {k for _,k,_ in events} >= {"AtlasView","NodeView","OutEdgeView","Graph","DiGraph","MultiGraph","MultiDiGraph"}
report.update(complete=False, experiment="full-NetworkX-3.3-OneFile-templates", class_attribution=False)
print(json.dumps(report))
save(OUT/"summary.json",report)
if CHECK: sys.exit(0)
identity=candidate_identity(ROOT)
assert identity["head"]==rev and not identity["status"]
report.update(head=rev, sdk="10.0.403", carrier=os.environ.get("GITHUB_SHA"), mode="native-aot-onefile")
assert subprocess.check_output(["dotnet","--version"],cwd=ROOT,env=env,text=True).strip()=="10.0.403"
def first(row,case):
    if row["status"]!="unsupported":
        return {"category":row["status"]}
    err=(case/"evidence/build.stderr").read_text(errors="replace")
    matches=list(re.finditer(r"(?m)^\[E\d{4}\] Error:",err))
    assert matches
    block=err[matches[0].start():matches[1].start() if len(matches)>1 else None]
    source=re.search(r"(networkx/[A-Za-z0-9_./]+\.py)(?::(\d+):(\d+))?",block)
    category="other-rejection"
    if "networkx/utils/configs.py:183:1" in block:
        category="decorated-base"
    elif "普通多继承C3" in block:
        category="c3-unattributed-module"
        if source: category={"coreviews":"c3-view-module","reportviews":"c3-report-module","multidigraph":"c3-diamond-module"}.get(Path(source[1]).stem,"c3-other-module")
    elif source and source[1]=="networkx/utils/decorators.py" and source[2] in ("916","917"):
        category="decorator-dynamic-source"
    return {"category":category,"observed_locations":re.findall(r"networkx/utils/(?:configs|decorators)\.py:\d+:\d+",err),"first_block":block[:1300],"source":source.groups() if source else None,"exact_class":None,"route_proof":False}

# Cargo reuses dependencies, but every product is run before changing flags.
# The verifier records the actual driver features and CLI hash, not just intent.
target=OUT/"cargo-target"
arms={"control":["native-linked-diamond"],
      "trial":["native-linked-diamond","native-dataclass-templates"]}

def trace_delivery(case):
    # run_case already required a native shell, no loose libpython or provider
    # manifest in the private dist, then moved only the binary and removed inputs.
    # Independently rerun that delivery with a fresh HOME/cwd/temp and path trace.
    from run_projects_gate import run_process
    binary=case/"搬迁 product"/entry.stem
    assert binary.is_file() and not binary.is_symlink()
    evidence=case/"evidence"
    scratch=case/"trace-cold"
    scratch.mkdir()
    home,temp,cwd=(scratch/name for name in ("home","temp","cwd"))
    for folder in (home,temp,cwd):
        folder.mkdir()
    log=evidence/"provider.strace"
    trace_env={"PATH":"","LC_ALL":"C.UTF-8","NO_COLOR":"1","HOME":str(home),
               "TMPDIR":str(temp),"XDG_CACHE_HOME":str(home/".cache")}
    command=["/usr/bin/strace","-f","-qq","-z","-s","4096","-e",
             "trace=execve,execveat,open,openat,openat2","-o",str(log),str(binary)]
    result=run_process(command,cwd,trace_env,evidence/"traced",90,evidence,check=False)
    assert not result["failure"] and result["exit"]==0
    assert (evidence/"traced.stdout").read_bytes()==cp.stdout and not (evidence/"traced.stderr").read_bytes()
    lines=log.read_text(errors="replace").splitlines()
    assert lines and any("execve(" in l and entry.stem in l for l in lines)
    pattern=re.compile(r'libpython|ryupy\.cpython|cpython-provider\.json|ryupy-cpython\.json|/(?:python|pypy)[0-9.]*"|\.py[co]?"',re.I)
    hits=[l for l in lines if pattern.search(l)]
    save(evidence/"path_check.json",{"lines":len(lines),"hits":hits,"scope":"successful open and exec paths, not proof of all native bodies"})
    assert not hits
    return {"dist_provider_guard":True,"trace_lines":len(lines),"successful_python_paths":0}

def measure(label,features):
    command=["cargo","build","--locked","--release","-p","ryupy-cli","--message-format=json-render-diagnostics"]
    if features:
        command.extend(["--features",",".join(features)])
    log_path=OUT/(label+".jsonl")
    with log_path.open("xb") as log:
        subprocess.run(command,cwd=ROOT,env=dict(os.environ,CARGO_TARGET_DIR=str(target)),stdout=log,check=True)
    records=[json.loads(l) for l in log_path.read_text().splitlines()]
    assert records[-1]["reason"]=="build-finished" and records[-1]["success"]
    [exe]=[Path(x["executable"]) for x in records if x.get("executable") and x["target"]["name"]=="ryupy"]
    assert exe.resolve(strict=True)==target/"release/ryupy"
    by_crate={}
    for crate in ("ryupy_driver","ryupy_mir","ryupy_hir"):
        [flags]=[x["features"] for x in records if x.get("reason")=="compiler-artifact" and x["target"]["name"]==crate]
        assert ("native-dataclass-templates" in flags)==(label=="trial"), (crate,flags)
        by_crate[crate]=sorted(flags)
    assert {"native-abc-views","native-linked-diamond"} <= set(by_crate["ryupy_driver"])
    assert "native-declared-slots" not in by_crate["ryupy_driver"]
    assert candidate_identity(ROOT)==identity
    cli_hash=digest(exe.read_bytes())
    case=OUT/label
    row=run_case(exe,Path(sys.executable).resolve(strict=True),store,env,project,{("networkx","3.3"):ARCH.name},case)
    assert digest(exe.read_bytes())==cli_hash
    evidence=case/"evidence"
    assert (evidence/"cp.stdout").read_bytes()==cp.stdout and (evidence/"cp.stderr").read_bytes()==cp.stderr
    build=json.loads((evidence/"build.json").read_text())
    cmd=build["command"]
    assert len(cmd)==9 and cmd[:3]==[str(exe),"--native","build"] and cmd[4:6]==["--onefile","-o"] and cmd[7]=="-I"
    work=Path(cmd[3]).parent
    assert work.parent==case and not work.exists() and Path(cmd[3]).name==entry.name
    assert Path(cmd[6])==work/"build" and Path(cmd[8])==work/"sources/networkx-3.3/networkx-3.3"
    if row["status"]=="native":
        assert row["runtime_exit"]==0 and (evidence/"native.stdout").read_bytes()==cp.stdout
        assert (evidence/"native.stderr").read_bytes()==cp.stderr
        row["provider_observation"]=trace_delivery(case)
    return dict(row,**first(row,case),crate_features=by_crate,cli_sha256=cli_hash,cargo=command)

def admissible(label,row):
    if label=="trial" and row.get("status")=="native":
        return row.get("provider_observation",{}).get("successful_python_paths")==0
    if (row.get("status")!="unsupported" or row.get("build_exit")!=1
            or not (row.get("detail") or "").startswith("[E0100] Error:")):
        return False
    if label=="control":
        return row["category"]=="decorated-base"
    return (row["category"]=="decorator-dynamic-source" and
            {"networkx/utils/decorators.py:916:20","networkx/utils/decorators.py:917:9"}
            <= set(row["observed_locations"]))

for label,features in arms.items():
    try:
        row=measure(label,features)
    except Exception as e:
        traceback.print_exc()
        row={"status":"invalid-evidence","detail":str(e),"category":"toolchain-or-evidence"}
    report["arms"][label]=row
    print(label,row["status"],row["category"],flush=True)
    save(OUT/"summary.json",report)
assert candidate_identity(ROOT)==identity
audit_sources(ROOT,store,[project])
results=report["arms"]
valid=set(results)==set(arms) and all(admissible(k,v) for k,v in results.items())
if valid:
    for crate,flags in results["control"]["crate_features"].items():
        if set(results["trial"]["crate_features"][crate]) != set(flags) | {"native-dataclass-templates"}:
            valid=False
    if results["trial"]["cli_sha256"]==results["control"]["cli_sha256"]:
        valid=False
report.update(complete=valid,native_arms=[k for k,v in results.items() if v["status"]=="native"],
              rejected_arms=[k for k,v in results.items() if v["status"]=="unsupported"])
save(OUT/"summary.json",report)
with open(os.environ.get("GITHUB_STEP_SUMMARY",OUT/"summary.md"),"a") as md:
    print("### Full NetworkX 3.3 · linked vs linked + templates, not a promotion gate",file=md)
    print("|arm|status|first observed boundary|\n|---|---|---|",file=md)
    for k,v in results.items():
        print(f'|{k}|{v["status"]}|{v["category"]}|',file=md)
    print(f'\nNative outputs matched: {len(report["native_arms"])}/2. A recorded refusal is not native execution.',file=md)
if report["rejected_arms"]:
    print("::warning::NetworkX remains unsupported on: "+", ".join(report["rejected_arms"]))
sys.exit(0 if valid else 1)
