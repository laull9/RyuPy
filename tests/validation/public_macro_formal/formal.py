"""First prospective strict host/precision pilot, then formal only if all gates pass. No RSS, no profiler."""
import collections,hashlib,json,os,pathlib,platform,re,shutil,statistics,subprocess as sp,sys,signal,tempfile,time
from screen import snapshot,check,pilot
from gate import gate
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
    expected_runtime={"main":"f65001a51b7c00497f8d0d55d3eefd6193ffaaa3c11118e516057c4ebce99366","v30":"79daa6a0928260d798f1de8442da005d9d7aa2f126b1dcc9f562c143a6c17009"}
    assert runtimes[name]==expected_runtime[name],("exact independently validated Runtime bytes mismatch",name,runtimes[name])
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
    expected_sha={"traffic":["9efed6f4ccc27d2fcf2ccf645363d1f4b9dfafde291f37554be5a245a197cc76","d9e577a6850ef6ead11656c9b67b1f98fe425ea21a8d7364ebdf2979fa3543e1","073aff809063ccd775fe1e94306ac3ff225182cdd5ed59b8f0b54f4bc9d44c3d","3a556e9a4a74e7cb491356566a3115c1a8ea8f817b0a44b49e77bbd0086c9bca"],"weather":["49184b81b7566ef7e83eabc1ceac5db749bbcbf7264f1b2d265a9a76d5339ed5","d321ffef88da223e67e12c95cc7741705f5c8a2b47b5a62e1aa9194b0588cfb8","589fe581cf0611b0117c9dbee93cb57ec78ff2e70ccfb5b8bedf5791fcd0347a","2180e10bbae159586572fa79a44adad9514e74ccf60d094cb362e71fecb8aec4"]}
    assert H(ref.stdout)==expected_sha[DATASET][n-1]
    oracle[n]=trip(ref)
    print("PUBLIC_MACRO_DUAL_CP",DATASET,n,receipt(ref),flush=True)
assert inventory(DATA)==data_hash
targets={};moved_hashes={};aot_env={}
for name in ROOTS:
    src=TOP/("compiler-input-"+name);shutil.copytree(oracle_src,src)
    src_incs=[src/p.relative_to(oracle_src) for p in incs]
    input_entry=src/entry.name;assert sha(input_entry)==sha(entry)
    out=src/"aot";args=[clis[name],"--native","build",input_entry,"-o",out,*[x for p in src_incs for x in ("-I",p)],"--aot"]
    built=call(args,src,ENV,1200);r=raw(name+"-build",built);assert built.returncode==0,r
    dist=out/(DATASET+".dist");exe=dist/DATASET;assert exe.is_file()
    image_header(exe,"linux-x64")
    assert not any(p.name=="cpython-provider.json" or p.name.lower().startswith(("libpython","ryupy.cpython")) or p.suffix in (".py",".pyc",".pyd") for p in dist.rglob("*"))
    rsp,=out.rglob("*.ilc.rsp");(OUT/(name+".ilc.rsp")).write_bytes(rsp.read_bytes())
    paths=[]
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        if line.strip().startswith("-r:"):
            p=P(line.strip()[3:].strip('"'))
            if p.name=="RyuPy.Runtime.dll":paths.append(p)
    runtime,=paths;assert (DATASET+".dll").encode() in rsp.read_bytes() and sha(runtime)==runtimes[name]
    moved=TOP/("移 formal "+name);shutil.copytree(dist,moved);target=moved/DATASET;assert sha(target)==sha(exe)
    targets[name]=target;moved_hashes[name]=inventory(moved)
    shutil.rmtree(src);assert not src.exists()
    e=clean(TOP/("home-"+name));e.update(DOTNET_ROOT="/absent",PYTHONHOME="/absent");aot_env[name]=e
    for n in range(1,5):
        r=call([target,str(n)],DATA,e);expect(r,oracle[n])
        print("PUBLIC_FORMAL_MOVED",DATASET,name,n,raw(name+"-moved-"+str(n),r),flush=True)
    base=TOP/("ld-"+name);r=call([target,"1"],DATA,dict(e,LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(base)));expect(r,oracle[1])
    logs=list(TOP.glob(base.name+".*"));assert logs and all(p.stat().st_size>0 for p in logs)
    trace=b"\n".join(p.read_bytes() for p in logs);assert b"transferring control:" in trace and not re.search(rb"libpython|RyuPy[.]CPython|libcoreclr|libhostfxr",trace,re.I)
    (OUT/(name+"-loader.txt")).write_bytes(trace)
save("actual-product-inventory.json",moved_hashes)
oracle_source_hash=inventory(oracle_src)
def verify():
    assert inventory(DATA)==data_hash and inventory(oracle_src)==oracle_source_hash
    for name,repo in ROOTS.items():
        assert git(repo,"rev-parse","HEAD")==COMMITS[name] and git(repo,"rev-parse","HEAD^{tree}")==identity[name]["tree"]
        assert sha(clis[name])==identity[name]["cli_sha"] and not (TOP/("compiler-input-"+name)).exists()
        assert inventory(targets[name].parent)==moved_hashes[name]

# No statistics/trace marker in scored processes. Exact original host policy.
LABELS="CcMmRr"
ORDERS=tuple("".join(LABELS[(i+k)%6] for i in (0,1,5,2,4,3)) for k in range(6))
assert len(set((a,b) for s in ORDERS for a,b in zip(s,s[1:])))==30
assert all(sorted(s)==sorted(LABELS) for s in zip(*ORDERS))
for a,b in (("C","M"),("C","R"),("M","R")):
    assert sum(order.index(a)<order.index(b) for order in ORDERS)==3
PAIRS=(("C","M"),("C","R"),("M","R"))
def pair_rows(rows,a,b):
    # Explicit actual list order, never infer from sorted JSON dictionary or labels.
    translate={a:"C",a.lower():"c",b:"R",b.lower():"r"}
    res=[]
    for row in rows:
        res.append({dose:{translate[x["label"]]:x["trial"] for x in observations if x["label"] in translate}
                    for dose,observations in row})
    return res
class Refused(Exception):pass
def expired(*args):raise TimeoutError("child time limit")
signal.signal(signal.SIGALRM,expired)
def trial(dose,label):
    arm=label.upper();n=dose+1
    if arm=="C":cmd=[CP["3.12.13"],"-SB",entry,str(n)];env=cp_env
    else:
        name="main" if arm=="M" else "v30";cmd=[targets[name],str(n)];env=aot_env[name]
    want=oracle[n]
    assert not any(k.startswith(("RYUPY_","DOTNET_EventPipe","DOTNET_EnableEventPipe","LD_DEBUG")) for k in env)
    with tempfile.TemporaryDirectory(dir=TOP) as tmp:
        d=P(tmp);out=d/"out";err=d/"err"
        with open("/dev/null","rb") as stdin,out.open("wb") as stdout,err.open("wb") as stderr:
            fds=[(os.POSIX_SPAWN_DUP2,f.fileno(),i) for i,f in enumerate((stdin,stdout,stderr))]
            old=os.getcwd();os.chdir(DATA)
            try:
                start=time.monotonic_ns()
                pid=os.posix_spawn(str(cmd[0]),list(map(str,cmd)),env,file_actions=fds,setpgroup=0,setsigdef=(signal.SIGPIPE,))
                signal.alarm(60)
                try:
                    state=os.waitid(os.P_PID,pid,os.WEXITED|os.WNOWAIT);end=time.monotonic_ns()
                except TimeoutError:
                    os.killpg(pid,signal.SIGKILL);os.wait4(pid,0);raise
                finally:signal.alarm(0)
                assert state.si_pid==pid
                child,status,u=os.wait4(pid,0)
            finally:os.chdir(old)
            assert child==pid and status==0
            try:os.killpg(pid,0)
            except ProcessLookupError:pass
            else:raise Refused("worker still present")
        actual=out.read_bytes();error=err.read_bytes()
        assert (status,actual,error)==want,(dose,label,status,len(actual),H(actual),len(error),H(error))
        return dict(pid=pid,exit=status,stdout_B=len(actual),sha=H(actual),stderr_B=len(error),stderr_sha=H(error),
                    wall_us=(end-start)/1000,user_us=round(u.ru_utime*1e6),sys_us=round(u.ru_stime*1e6),cpu_us=round((u.ru_utime+u.ru_stime)*1e6),
                    minor=u.ru_minflt,major=u.ru_majflt,vol=u.ru_nvcsw,invol=u.ru_nivcsw)
verify()
CORE=min(os.sched_getaffinity(0));allowed=sorted(os.sched_getaffinity(0))
os.sched_setaffinity(0,{CORE})
save("host-identity.json",{"allowed_before":allowed,"core":CORE,"clock":time.get_clock_info("monotonic").resolution,
    "cpu":next(l for l in P("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")),"kernel":os.uname().release,
    "clock_ticks":os.sysconf("SC_CLK_TCK")})
points=[]
def host_point(tag,log):
    p=snapshot(CORE);points.append(p)
    print(json.dumps({"tag":tag,"snapshot":p}),file=log,flush=True)
    if len(points)>=2:
        try:check(points,CORE)
        except (KeyError,TypeError,ValueError,AssertionError,IndexError,AttributeError) as e:raise Refused("host: "+str(e))
def scheduled(k,phase):
    dose_order=[(i+k)%4 for i in (0,1,3,2)] if phase=="formal" else ((0,1,3,2),(1,2,0,3),(2,3,1,0))[k]
    return [(d,ORDERS[(k+d)%6]) for d in dose_order]
def run_row(order,phase,k,log):
    row=[]
    for n,seq in order:
        block=[]
        for label in seq:
            r=trial(n,label)
            obs={"label":label,"trial":r}
            print(json.dumps({"phase":phase,"block":k,"dose":n,"order":seq,"position":len(block),"label":label,"trial":r}),file=log,flush=True)
            block.append(obs)
            if not 20000<=r["user_us"]<=15000000:
                raise Refused(f"{phase}: duration outside 20ms..15s user, dose={n}, label={label}, actual={r['user_us']}")
        row.append((n,block))
    return row
stage="initial host screen"
try:
    with (OUT/"host-snapshots.jsonl").open("x") as hl,(OUT/"pilot-raw.jsonl").open("x") as pl:
        host_point("initial-a",hl);time.sleep(.25);host_point("initial-b",hl)
        stage="unscored three-group natural precision pilot"
        preliminary=[]
        for k in range(3):
            row=run_row(scheduled(k,"pilot"),"pilot",k,pl);preliminary.append(row)
            host_point("pilot-"+str(k),hl);save("pilot-"+str(k)+".json",row)
        for a,b in PAIRS:
            try:pilot(pair_rows(preliminary,a,b))
            except ValueError as e:raise Refused("pilot "+a+b+": "+str(e))
        print("PUBLIC_FORMAL_PILOT_ELIGIBLE",DATASET,flush=True)
        verify();host_point("pre-formal",hl)
        stage="formal twelve-block natural qualification"
        schedule=[scheduled(k,"formal") for k in range(12)];save("formal-schedule.json",schedule)
        rows=[]
        with (OUT/"formal-raw.jsonl").open("x") as fl:
            for k,order in enumerate(schedule):
                row=run_row(order,"formal",k,fl);rows.append(row)
                host_point("formal-"+str(k),hl);save("formal-"+str(k)+".json",row)
        verify();host_point("final",hl)
        stage="strict original 51e3 pairwise gate"
        results={}
        for a,b in PAIRS:
            mapped=pair_rows(rows,a,b)
            results[a+b]={scope:{metric:gate(mapped,1,metric,True,steady) for metric in ("user_us","cpu_us","wall_us")}
                for scope,steady in (("anchor_original",False),("marginal_natural_group",True))}
        reasons={pair:{scope:{key:val["refused"] for key,val in metrics.items() if val["refused"]} for scope,metrics in scopes.items()} for pair,scopes in results.items()}
        if any(x for y in reasons.values() for x in y.values()):
            save("gate-refusal.json",{"stage":stage,"refused":reasons,"result":None,"no_RSS":True})
            raise Refused("one or more exact original/slope CPU or wall gates refused: "+json.dumps(reasons))
        save("qualified.json",{"dataset":DATASET,"scope":"15s and adjacent precision/host/AA qualified original anchor and whole natural additional groups only","metrics":results,"no_RSS":True})
        print("PUBLIC_FORMAL_QUALIFIED",DATASET,json.dumps(results,sort_keys=True),flush=True)
except (Refused,TimeoutError,OSError,KeyError,TypeError,ValueError,AssertionError,IndexError,AttributeError) as e:
    save("refused.json",{"dataset":DATASET,"stage":stage,"reason":str(e),"result":None,"no_RSS":True})
    print("PUBLIC_FORMAL_NO_SCORE",DATASET,stage,str(e),flush=True)
    sys.exit(75)
