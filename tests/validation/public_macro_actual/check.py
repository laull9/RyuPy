"""Exact public macro applications, dual CP references and source-removed real JIT/AOT.
No timing comparison. Cumulative allocation and qualified JIT sampled runtime-frame discovery separately."""
import collections,hashlib,json,os,pathlib,platform,re,shutil,statistics,subprocess as sp,sys,traceback
from urllib.parse import urlparse
P=pathlib.Path;H=lambda b:hashlib.sha256(b).hexdigest()
WORK=P(os.environ["WORKROOT"]);TOP=WORK/"actual";TOP.mkdir();OUT=WORK/"receipts";OUT.mkdir(exist_ok=True)
HARNESS=P(__file__).resolve().parent;GITROOT=P(os.environ["GITHUB_WORKSPACE"])
ROOTS={"main":GITROOT/"main","v30":GITROOT/"latest"}
COMMITS={"main":"f6a7c36ac3e10e6d30ab3719e22656e4348bea1a","v30":"dd3d544265d78b67497399bfd4e4381268c3c429"}
ROOT=ROOTS["v30"];sys.path.insert(0,str(ROOT/"tests"));sys.path.insert(0,str(ROOT/"tests/aot"))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
from manifest_verify import image_header
import fetch_projects
DATA=P(os.environ["FROZEN_PROJECTION"]);DATASET=os.environ["DATASET"]
LOCK_ID={"traffic":"243164d787e04c658dee20c599a24a024194b87eff3158b59b315adc5b041eca","weather":"42fb9eb5f915e6b4ca8954e8b7fb2783ffa97d1da263e6b3793d988f14f119af"}
assert sys.platform=="linux" and platform.machine()=="x86_64" and DATASET in LOCK_ID
ENV={k:v for k,v in os.environ.items() if not k.startswith(("RYUPY_","DOTNET_EventPipe","DOTNET_EnableEventPipe","LD_DEBUG","PYTHONWARNINGS","PYTHONPATH"))}
ENV.update(PYTHONHASHSEED="0",PYTHON_COLORS="0",PYTHONDONTWRITEBYTECODE="1")
def call(cmd,cwd,env=ENV,timeout=900):
    return sp.run(list(map(str,cmd)),cwd=cwd,env=env,capture_output=True,timeout=timeout)
def git(root,*a):return sp.check_output(["git","-C",str(root),*a]).decode().strip()
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def inventory(p):return {str(x.relative_to(p)):sha(x) for x in sorted(p.rglob("*")) if x.is_file()}
def save(name,v):(OUT/name).write_text(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
def receipt(r):
    return dict(exit=r.returncode,stdout_B=len(r.stdout),stdout_sha=H(r.stdout),stderr_B=len(r.stderr),stderr_sha=H(r.stderr),error=r.stderr.decode("utf-8","backslashreplace")[-1500:])
def raw(name,r):
    (OUT/(name+".stdout")).write_bytes(r.stdout);(OUT/(name+".stderr")).write_bytes(r.stderr)
    return receipt(r)
def trip(r):return r.returncode,r.stdout,r.stderr
def expect(r,want):assert trip(r)==want,receipt(r)
def clean(home):
    home.mkdir();tmp=home/"tmp";tmp.mkdir()
    return dict(PATH="",HOME=str(home),TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp),LC_ALL="C.UTF-8",PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0",PYTHON_COLORS="0")
CP={"3.9.25":P(os.environ["CP39"]),"3.12.13":P(sys.executable)}
for v,p in CP.items():
    r=call([p,"-IS","-c","import platform;print(platform.python_version())"],TOP,ENV,30)
    assert (r.returncode,r.stdout.decode().strip(),r.stderr)==(0,v,b"")
assert sha(DATA/"dataset-lock.json")==LOCK_ID[DATASET]
lock=json.loads((DATA/"dataset-lock.json").read_bytes());assert not lock["timing_performed"] and len(lock["groups"])==4
expected_names={"dataset-lock.json"}
for i,g in enumerate(lock["groups"]):
    f=DATA/g["projection"]["name"]
    assert f.name==f"{DATASET}-{i}.tsv" and sha(f)==g["projection"]["sha256"] and f.stat().st_size==g["projection"]["bytes"]
    expected_names.add(f.name)
assert {x.name for x in DATA.iterdir()}==expected_names and all(x.is_file() and not x.is_symlink() for x in DATA.iterdir())
data_hash=inventory(DATA);save("data-lock.json",lock)
runtimes={};clis={};identity={}
for name,repo in ROOTS.items():
    assert git(repo,"rev-parse","HEAD")==COMMITS[name] and not git(repo,"status","--porcelain","--untracked-files=no")
    tree=git(repo,"rev-parse","HEAD^{tree}")
    if name=="v30":assert tree=="83c424fb03d02b3f5c4a6fcdfa1f03ee01b9680a"
    p,=list((repo/"target/release/build").glob("ryupy-driver-*/out/runtime_payload.rs"))
    line,=[x for x in p.read_text().splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
    runtime_path=line.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')
    runtime=P(json.loads(runtime_path))
    assert runtime.is_file()
    runtimes[name]=sha(runtime);cli=repo/"target/release/ryupy";clis[name]=cli
    identity[name]={"source":COMMITS[name],"tree":tree,"cli_sha":sha(cli),"runtime_sha":runtimes[name],"payload_sha":sha(p)}
save("identity.json",identity|{"dataset":DATASET,"source_lock":LOCK_ID[DATASET],"input_inventory":data_hash,
    "app_sha":sha(HARNESS/(DATASET+".py")),"reference_sha":sha(HARNESS/"reference.py"),"CP":{k:sha(v.resolve()) for k,v in CP.items()}})
print("PUBLIC_MACRO_EXACT_IDENTITY",json.dumps(identity,sort_keys=True),flush=True)
# Original locked SortedContainers source used only by the traffic application.
oracle_src=TOP/"oracle-source";oracle_src.mkdir();entry=oracle_src/(DATASET+".py")
shutil.copyfile(HARNESS/(DATASET+".py"),entry)
incs=[]
if DATASET=="traffic":
    _,rows=load_inputs(ROOT);row=next(r for r in rows if r["id"]=="sortedcontainers")
    name,version=row["pypi"],row["version"]
    line,=[x.split("\t") for x in (ROOT/"tests/projects/lock.tsv").read_text().splitlines() if x.startswith("sortedcontainers\t2.4.0\t")]
    _,_,filename,digest,url=line
    assert any(x.split("\t")==line for x in (ROOTS["main"]/"tests/projects/lock.tsv").read_text().splitlines())
    assert digest=="25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88" and urlparse(url).hostname=="files.pythonhosted.org"
    locked=oracle_src/"locked";(locked/"_dist").mkdir(parents=True)
    archive=locked/"_dist"/filename;assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/(name+"-"+version));audit_sources(ROOT,locked,[row]);incs=[P(x) for x in source_dirs([row],locked)]
    save("original-package.json",{"name":name,"version":version,"archive_sha":digest,"original_source_inventory":inventory(locked)})
cp_env=clean(TOP/"cp-home");cp_env["PYTHONPATH"]=os.pathsep.join(map(str,incs))
oracle={}
for n in range(1,5):
    ref=call([CP["3.12.13"],"-SB",HARNESS/"reference.py",DATASET,str(n)],DATA,cp_env)
    raw(f"independent-CP-reference-{n}",ref);assert ref.returncode==0 and ref.stdout and not ref.stderr
    for v,p in CP.items():
        r=call([p,"-SB",entry,str(n)],DATA,cp_env);rr=raw(f"original-CP-{v}-{n}",r)
        assert trip(r)==trip(ref),(DATASET,n,v,rr)
    oracle[n]=trip(ref)
    print("PUBLIC_MACRO_DUAL_CP",DATASET,n,receipt(ref),flush=True)
assert inventory(DATA)==data_hash
frontiers=[];targets={};modes={}
for name in ROOTS:
    src=TOP/("compiler-input-"+name);shutil.copytree(oracle_src,src)
    input_entry=src/entry.name;assert sha(input_entry)==sha(entry)
    src_incs=[src/p.relative_to(oracle_src) for p in incs]
    for mode in ("jit","aot"):
        label=name+"-"+mode;stage="building"
        try:
            out=src/mode;args=[clis[name],"--native","build",input_entry,"-o",out,*[x for p in src_incs for x in ("-I",p)]]
            if mode=="aot":args+=["--aot"]
            built=call(args,src,ENV,1200);r=raw(label+"-build",built)
            print("PUBLIC_MACRO_BUILD",DATASET,label,r,flush=True);assert built.returncode==0,r
            dist=out/(DATASET+".dist") if mode=="aot" else out;exe=dist/DATASET;assert exe.is_file()
            image_header(exe,"linux-x64")
            assert not any(p.name=="cpython-provider.json" or p.name.lower().startswith(("libpython","ryupy.cpython")) for p in dist.rglob("*"))
            if mode=="aot":
                assert not any(p.suffix in (".py",".pyc",".pyd") for p in dist.rglob("*"))
                rsp,=out.rglob("*.ilc.rsp");(OUT/(label+".ilc.rsp")).write_bytes(rsp.read_bytes())
                paths=[]
                for line in rsp.read_text(encoding="utf-8-sig").splitlines():
                    if line.strip().startswith("-r:"):
                        p=P(line.strip()[3:].strip('"'))
                        if p.name=="RyuPy.Runtime.dll":paths.append(p)
                runtime,=paths;assert (DATASET+".dll").encode() in rsp.read_bytes()
            else:runtime,=dist.rglob("RyuPy.Runtime.dll")
            assert sha(runtime)==runtimes[name]
            moved=TOP/("移 release "+label);shutil.copytree(dist,moved);target=moved/DATASET
            targets[label]=target
            modes[label]={"entry_sha":sha(exe),"actual_runtime_sha":sha(runtime),"inventory":inventory(moved)}
            print("PUBLIC_MACRO_PRODUCT",DATASET,label,sha(exe),sha(runtime),flush=True)
        except Exception as exc:
            frontiers.append({"label":label,"stage":stage,"error":repr(exc)});print("PUBLIC_MACRO_BUILD_HOLD",DATASET,label,repr(exc),flush=True)
    shutil.rmtree(src);assert not src.exists()
    print("PUBLIC_MACRO_COMPILER_INPUT_REMOVED",name,flush=True)
# Only independent CP reference inputs remain; no actual compiler source path.
stats={};valid={}
for label,target in targets.items():
    stage="moved"
    name,mode=label.split("-")
    env=clean(TOP/("home-"+label))
    env["DOTNET_ROOT"]=str(P(shutil.which("dotnet")).resolve().parent) if mode=="jit" else "/absent"
    if mode=="aot":env["PYTHONHOME"]="/absent"
    try:
        for n in range(1,5):
            r=call([target,str(n)],DATA,env);rr=raw(f"{label}-moved-{n}",r)
            assert trip(r)==oracle[n],rr
            print("PUBLIC_MACRO_MOVED",DATASET,label,n,rr,flush=True)
        stage="loader"
        if mode=="aot":
            base=TOP/("ld-"+label);r=call([target,"1"],DATA,dict(env,LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(base)))
            expect(r,oracle[1]);logs=list(TOP.glob(base.name+".*"));assert logs and all(p.stat().st_size>0 for p in logs)
            trace=b"\n".join(p.read_bytes() for p in logs)
            assert b"transferring control:" in trace and not re.search(rb"libpython|RyuPy[.]CPython|libcoreclr|libhostfxr",trace,re.I)
            (OUT/(label+"-loader.txt")).write_bytes(trace)
        else:
            # JIT has allowed CLR but not stock Python execution.
            base=TOP/("ld-"+label);r=call([target,"1"],DATA,dict(env,LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(base)))
            expect(r,oracle[1]);logs=list(TOP.glob(base.name+".*"));assert logs and all(p.stat().st_size>0 for p in logs)
            trace=b"\n".join(p.read_bytes() for p in logs)
            assert b"transferring control:" in trace and not re.search(rb"libpython|RyuPy[.]CPython",trace,re.I)
            (OUT/(label+"-loader.txt")).write_bytes(trace)
        stage="separate anchor cumulative allocation"
        values=[]
        for i in range(3):
            sf=TOP/(label+"-stat-"+str(i)+".json")
            r=call([target,"1"],DATA,dict(env,RYUPY_STATS=str(sf)));expect(r,oracle[1])
            assert sf.is_file();d=json.loads(sf.read_bytes());v=d["alloc_bytes"]
            assert isinstance(v,(int,float)) and int(v)==v and 0<v<2**53
            assert d["jit_methods"]==0 if mode=="aot" else d["jit_methods"]>0
            (OUT/(label+"-stat-"+str(i)+".json")).write_bytes(sf.read_bytes());values.append(int(v))
        stats[label]={"alloc_bytes":values,"median":statistics.median(values),"min":min(values),"max":max(values)}
        assert inventory(target.parent)==modes[label]["inventory"] and inventory(DATA)==data_hash
        valid[label]=True
        print("PUBLIC_MACRO_ALLOC",DATASET,label,json.dumps(stats[label],sort_keys=True),flush=True)
    except Exception as exc:
        frontiers.append({"label":label,"stage":stage,"error":repr(exc)});print("PUBLIC_MACRO_ACTUAL_HOLD",DATASET,label,stage,repr(exc),flush=True)
save("actual.json",{"products":modes,"valid":valid,"stats":stats,"frontiers":frontiers,"semantic_complete":len(valid)==4})
# Previously qualified exact CLR parser/markers; only v30 actual JIT trace, not AOT attribution.
# Recalibrate on this runner, no perf_event_open/sysctl, no measured timing score.
traces=[];qualified={}
try:
    assert valid.get("v30-jit") and valid.get("v30-aot")
    def build_tool(name,pkg):
        ts=TOP/name;ts.mkdir();(ts/"Program.cs").write_bytes((HARNESS/(name+".cs")).read_bytes())
        reference='<ItemGroup><PackageReference Include="Microsoft.Diagnostics.Tracing.TraceEvent" Version="[3.1.21]"/></ItemGroup>' if pkg else ''
        (ts/(name+".csproj")).write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup>'+reference+'</Project>')
        r=call(["dotnet","build","-c","Release","-o","bin-out"],ts,ENV,300);assert r.returncode==0,raw(name+"-build",r)
        if pkg:
            d=json.loads((ts/"obj/project.assets.json").read_bytes())["libraries"]["Microsoft.Diagnostics.Tracing.TraceEvent/3.1.21"]["sha512"]
            assert d=="/OrJFKaojSR6TkUKtwh8/qA9XWNtxLrXMqvEb89dBSKCWjaGVTbKMYodIUgF5deCEtmd6GXuRerciXGl5bhZ7Q=="
        return ts/"bin-out"/name
    parser=build_tool("TraceReadStack",True);cal=build_tool("StackCalibration",False)
    def trace(exe,args,cwd,env,path,want):
        opts=dict(env,DOTNET_EnableEventPipe="1",DOTNET_EventPipeConfig="Microsoft-Windows-DotNETRuntime:0x40000019:5",
            DOTNET_EventPipeEnableStackwalk="1",DOTNET_EventPipeOutputPath=str(path),DOTNET_EventPipeCircularMB="256")
        proc=sp.Popen([str(exe),*args],cwd=cwd,env=opts,stdout=sp.PIPE,stderr=sp.PIPE)
        try:out,err=proc.communicate(timeout=900)
        except sp.TimeoutExpired:proc.kill();proc.communicate();raise
        assert (proc.returncode,out,err)==want and path.is_file(),(proc.returncode,out[:300],err[:500])
        r=call([parser,path],TOP,ENV,900);assert r.returncode==0,receipt(r)
        d=json.loads(r.stdout);d["actual_pid"]=proc.pid
        assert d["rawLost"]==0 and d["records"]==d["rawCount"] and set(d["rawPids"])==set(d["pids"])=={proc.pid}
        assert d["records"]>0 and d["unnamed"]==0
        path.unlink()
        for file in path.parent.glob(path.stem+"*.etlx"):file.unlink()
        return d
    for mode,t,marker,other in (("int","System.Int32[]","IntAllocSite","ShortAllocSite"),("short","System.Int16[]","ShortAllocSite","IntAllocSite")):
        d=trace(cal,[mode],TOP,ENV,TOP/(mode+".nettrace"),(0,b"ok\n",b""))
        assert d["records"]>=300 and d["types"].get(t,0)/d["records"]>=.90 and d["calibration"].get(t+"|"+marker,0)/d["types"][t]>=.90 and d["calibration"].get(t+"|"+other,0)==0
        save("cal-"+mode+".json",d)
    env=clean(TOP/"trace-home");env["DOTNET_ROOT"]=str(P(shutil.which("dotnet")).resolve().parent)
    for i in range(3):
        d=trace(targets["v30-jit"],["1"],DATA,env,TOP/("app-"+str(i)+".nettrace"),oracle[1])
        assert d["records"]>=100 and d["withStack"]/d["records"]>=.95 and d["resolved"]/d["records"]>=.95 and d["runtimeResolved"]/d["records"]>=.80
        save("app-trace-"+str(i)+".json",d);traces.append(d)
    counters=[]
    for d in traces:
        counts=collections.Counter()
        for label,n in d["runtimeFrames"].items():counts[label.split("|",1)[1].split(" <- ",1)[0]]+=n
        counters.append(counts)
    ranks={}
    for method,n in counters[0].items():
        vals=[c[method] for c in counters];ticks=[x["records"] for x in traces]
        row={"counts":vals,"ticks":ticks,"fractions":[a/b for a,b in zip(vals,ticks)]};ranks[method]=row
        if all(a>=100 and a>=.05*b for a,b in zip(vals,ticks)) and not method.startswith("RyuPy.Runtime.PyIOTextFile."):qualified[method]=row
    save("sampled-ranks.json",ranks)
    print("PUBLIC_MACRO_SAMPLE_NEAREST",DATASET,json.dumps(dict(sorted(ranks.items(),key=lambda x:-x[1]["counts"][0])[:20]),sort_keys=True),flush=True)
except Exception as exc:
    frontiers.append({"label":"v30-jit","stage":"EventPipe qualification","error":repr(exc)})
    print("PUBLIC_MACRO_TRACE_HOLD",DATASET,repr(exc),flush=True)
assert inventory(DATA)==data_hash
save("discovery.json",{"dataset":DATASET,"valid":valid,"stats":stats,"frontiers":frontiers,"trace_count":len(traces),"qualified_sampled_methods":qualified,
    "not_CPU_or_wall_or_RSS":True})
print("PUBLIC_MACRO_DISCOVERY",DATASET,json.dumps({"valid":valid,"stats":stats,"frontiers":frontiers,"trace_count":len(traces),"qualified_sampled_methods":qualified},sort_keys=True),flush=True)
assert len(valid)==4 and len(traces)==3,"actual/trace qualification holds; partial receipts preserved"
