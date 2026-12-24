"""新独立预注册共同Runtime资产的自然calls.py性能保护；原无效run不重计分。"""
import hashlib,json,os,pathlib,platform,random,re,shutil,signal,statistics,subprocess as sp,sys,tempfile,time
from screen import snapshot,check,pilot
P=pathlib.Path;med=statistics.median;H=lambda b:hashlib.sha256(b).hexdigest()
root,old,work,cp39,cp312,audit,host=map(lambda p:P(p).resolve(),sys.argv[1:])
out=work/"receipts";out.mkdir(parents=True)
src=root/"tests/validation/public_dynamic_common_timing"
base="c1e8d85892e79cfb02b8fee825aa9915e8143b66";base_tree="337e41fbf7a6980f1ab90246415d0babe7171528"
product="399a0f450148f0f881750ad80d57163b6981c10b";product_tree="27dc400e5b3e2720a5b4c6304cdfa81bef269c06"
assert sys.platform=="linux" and platform.machine()=="x86_64" and __debug__
def save(name,data):
    with (out/name).open("x") as f:json.dump(data,f,sort_keys=True,indent=2)
def sha(path):return H(path.read_bytes())
base_env={k:v for k,v in os.environ.items() if not k.startswith(("RYUPY_","DOTNET_EventPipe","PYTHONWARNINGS","PYTHONPATH"))}
base_env.update(PYTHONHASHSEED="0",PYTHON_COLORS="0",PYTHONDONTWRITEBYTECODE="1")
def run(cmd,cwd=None,env=None,timeout=900):
    r=sp.run(list(map(str,cmd)),cwd=cwd,env=base_env if env is None else env,capture_output=True,timeout=timeout)
    print("RUN",str(cmd[0]),r.returncode,len(r.stdout),H(r.stdout),len(r.stderr),r.stderr[-300:],flush=True)
    return r
def ok(cmd,cwd=None,env=None):
    r=run(cmd,cwd,env);assert r.returncode==0,(cmd,r.stdout,r.stderr)
    return r
def git(repo,*args):return ok(["git",*args],repo).stdout.decode().strip()
def same_source():
    assert git(old,"rev-parse","HEAD")==base and git(old,"rev-parse","HEAD^{tree}")==base_tree
    assert git(root,"rev-parse","HEAD^^")==product and git(root,"rev-parse","HEAD^^^{tree}")==product_tree
    assert not git(root,"diff","HEAD^^","HEAD","--","crates","runtime","tests/benchmarks","Cargo.lock")
    assert not git(root,"diff",base,product,"--","runtime","tests/benchmarks/calls.py","Cargo.lock")
    assert not git(old,"status","--porcelain","--untracked-files=no")
    assert not git(root,"status","--porcelain","--untracked-files=no")
same_source()
def clean_env(home,tmp):
    return {"PATH":"","LC_ALL":"C.UTF-8","HOME":str(home),"TMPDIR":str(tmp),
            "PYTHONHOME":"/absent","DOTNET_ROOT":"/absent"}
p_original=old/"tests/benchmarks/calls.py"
original=p_original.read_bytes()
assert original==(root/"tests/benchmarks/calls.py").read_bytes()
marker=b"total = 0\n"
assert original.count(marker)==1
head,body=original.split(marker,1)
# 重复驱动只在自然原循环/输出外加重复暴露；原1x源整个保持逐字未改。
repeat=head+b"import sys\nfor exposure in range(int(sys.argv[1])):\n"+b"".join(b"    "+line for line in (marker+body).splitlines(keepends=True))
fixture={"original":original,"repeat":repeat,"identity":(src/"identity.py").read_bytes()}
oracle_root=work/"oracle";oracle_root.mkdir()
for label,content in fixture.items():(oracle_root/(label+".py")).write_bytes(content)
for path,version in [(cp39,"3.9.25"),(cp312,"3.12.13")]:
    assert ok([path,"-IS","-c","import platform; print(platform.python_version())"]).stdout.decode().strip()==version
def cp(label,n):
    args=[str(n)] if label=="repeat" else []
    a=ok([cp39,"-EBS",oracle_root/(label+".py"),*args],oracle_root)
    b=ok([cp312,"-EBS",oracle_root/(label+".py"),*args],oracle_root)
    assert (a.stdout,a.stderr)==(b.stdout,b.stderr) and not a.stderr
    return a.stdout
expected={"original":cp("original",0),"identity":cp("identity",0)}
for n in (1,2,3):assert cp("repeat",n)==expected["original"]*n
for label,output in expected.items():(out/("oracle-"+label+".stdout")).write_bytes(output)
save("source.json",{"old":base,"new":product,"original_sha":H(original),"repeat_sha":H(repeat),"identity_sha":H(fixture["identity"]),"original_output_sha":H(expected["original"])})
def embedded(repo):
    payload,=list((repo/"target/release/build").glob("ryupy-driver-*/out/runtime_payload.rs"))
    files={}
    for line in payload.read_text().splitlines():
        match=re.fullmatch(r'\((".*?"), include_bytes!\((".*?")\)\),',line)
        if match:
            name=json.loads(match[1]);path=P(json.loads(match[2]))
            assert path.is_file() and path.resolve()==(payload.parent/"dotnet-artifacts/bin/RyuPy.CPython/release"/name).resolve()
            assert not P(name).is_absolute() and ".." not in P(name).parts and name not in files
            files[name]=path
    assert len(files)==9 and "RyuPy.Runtime.dll" in files and "RyuPy.CPython.dll" in files
    return files
old_payload=embedded(old);new_payload=embedded(root)
old_assets={name:sha(path) for name,path in old_payload.items()}
new_assets={name:sha(path) for name,path in new_payload.items()}
assert old_assets.keys()==new_assets.keys()
runtime_tree=git(old,"rev-parse","HEAD:runtime");assert runtime_tree==git(root,"rev-parse","HEAD:runtime")
canonical=json.dumps(old_assets,sort_keys=True,separators=(",",":")).encode()
address=H(canonical)
assert address=="c545484bdc5b6d682077a6b7159e90041849c1e479302621b36b6e647ed1d0ad"
assert old_assets["RyuPy.Runtime.dll"]=="4bcb3569c598439fe527f29d4d6d41323a35011302f3b158e3acc51af79fdcfa"
asset_dir=work/"content-runtime"/address;asset_dir.mkdir(parents=True)
for name,source in old_payload.items():
    path=asset_dir/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,path);path.chmod(0o444)
for directory in sorted([x for x in asset_dir.rglob("*") if x.is_dir()],key=lambda x:-len(x.parts)):
    directory.chmod(0o555)
asset_dir.chmod(0o555)
def verify_asset():
    assert {str(x.relative_to(asset_dir)):sha(x) for x in asset_dir.rglob("*") if x.is_file()}==old_assets
verify_asset()
version=ok(["dotnet","--version"]).stdout.decode().strip();assert version=="10.0.403"
save("runtime-asset.json",{"address":address,"source_runtime_tree":runtime_tree,"source_product":base,"sdk":version,
     "asset":old_assets,"default_old_embedded":old_assets,"default_candidate_embedded":new_assets,
     "default_old_cli":sha(old/"target/release/ryupy"),"default_candidate_cli":sha(root/"target/release/ryupy"),
     "mode":"existing RYUPY_RUNTIME_DIR developer override only; original products unchanged"})
print("ACTUAL_COMMON_RUNTIME_ASSET",address,runtime_tree,old_assets["RyuPy.Runtime.dll"],flush=True)
shared_env={**base_env,"RYUPY_RUNTIME_DIR":str(asset_dir)}
targets={};assets={}
save("compiler.json",{"C":sha(old/"target/release/ryupy"),"R":sha(root/"target/release/ryupy")})
for arm,repo in (("C",old),("R",root)):
    cli=repo/"target/release/ryupy";assert cli.is_file()
    for label,content in fixture.items():
        d=work/(arm+"-"+label);d.mkdir()
        f=d/(label+".py");f.write_bytes(content)
        args=["1"] if label=="repeat" else []
        # CLI wrapper不能传argv的旧产品不做虚假JIT；物理 repeat 真实外部argv，下方固定原件、identity真实JIT。
        if label!="repeat":
            jit=ok([cli,"--native","run",f],d)
            assert (jit.stdout,jit.stderr)==(expected[label],b"")
            shared_jit=ok([cli,"--native","run",f],d,shared_env)
            assert (shared_jit.stdout,shared_jit.stderr)==(expected[label],b"")
            verify_asset()
        target=d/"out"
        ok([cli,"--native","build",f,"--onefile","-o",target],d,shared_env)
        verify_asset()
        rsp=list((target/(label+".build")).rglob("*.ilc.rsp"));assert len(rsp)==1
        refs=[s.strip().removeprefix("-r:").strip('"') for s in rsp[0].read_text().splitlines()]
        pe,=[P(x) for x in refs if x.endswith("/"+label+".dll")]
        runtimes=sorted(set(P(x).resolve() for x in refs if x.endswith("/RyuPy.Runtime.dll")))
        runtime,=runtimes
        assert pe.is_file() and runtime.is_file()
        assert sha(runtime)==old_assets["RyuPy.Runtime.dll"],(label,arm,runtime)
        for ref in map(P,refs):
            if ref.name in old_assets:assert sha(ref)==old_assets[ref.name]
        print("ACTUAL_SHARED_ILC_RUNTIME",arm,label,sha(runtime),flush=True)
        image=json.loads(ok(["dotnet",audit,pe]).stdout)
        assert image["Sha256"].lower()==sha(pe)
        asset={"pe":sha(pe),"runtime":sha(runtime),"source":H(content)}
        if label=="identity":
            m=next(m for m in image["Methods"] if "::m" in m["Name"] and "_hot_identity[" in m["Name"])
            il=m["IL"];assert any(i["Op"]=="call" and "_leaf_identity[" in str(i["Arg"]) for i in il)
            assert not any(i["Op"] in ("newobj","newarr","box") for i in il)
            guards=[i for i in il if i["Op"]=="call" and "PyOps::Is[" in str(i["Arg"])]
            assert len(guards)==(1 if arm=="R" else 0)
            save(arm+"-hot-il.json",m)
            managed=work/("managed-"+arm);managed.mkdir()
            shutil.copy2(pe,managed/"entry.dll");shutil.copy2(runtime,managed/"RyuPy.Runtime.dll")
            for ref in map(P,refs):
                if ref.name in ("Microsoft.Data.Sqlite.dll","SQLitePCLRaw.core.dll","SQLitePCLRaw.batteries_v2.dll","SQLitePCLRaw.provider.e_sqlite3.dll"):
                    actual=managed/ref.name
                    if actual.exists():assert sha(actual)==sha(ref)
                    else:shutil.copy2(ref,actual)
        moved=work/("moved-"+arm+"-"+label);moved.mkdir()
        exe=target/(label+".onefile")/label;assert list(exe.parent.iterdir())==[exe]
        app=moved/"app";shutil.copy2(exe,app);shutil.rmtree(d)
        for n in ("empty","home","tmp"):(moved/n).mkdir()
        env=clean_env(moved/"home",moved/"tmp")
        logs={**env,"LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
        got=ok([app,*args],moved/"empty",logs)
        want=expected["original"] if label=="repeat" else expected[label]
        assert (got.stdout,got.stderr)==(want,b"")
        loader_paths=sorted(moved.glob("ld.*"));assert len(loader_paths)>=2 and all(x.stat().st_size for x in loader_paths)
        assert not any(token in x.read_text(errors="replace").lower() for x in loader_paths for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
        for i,log in enumerate(loader_paths):shutil.copy2(log,out/("%s-%s-loader-%d.log"%(arm,label,i)))
        asset["exe"]=sha(app);asset["loader"]=[sha(x) for x in loader_paths]
        targets[arm,label]=(app,moved/"empty",env);assets[arm,label]=asset
        if label=="repeat":
            for n in (2,3):
                observed=ok([app,str(n)],moved/"empty",env)
                assert (observed.stdout,observed.stderr)==(expected["original"]*n,b"")
save("assets.json",{"|".join(k):v for k,v in assets.items()})
assert len(set(v["runtime"] for v in assets.values()))==1
assert len(assets)==6
verify_asset();same_source()
print("ACTUAL_COMMON_RUNTIME_REQUALIFIED_BEFORE_ALLOCATION",address,flush=True)
alloc={}
for arm in "CR":
    managed=work/("managed-"+arm)
    rows=[]
    for process in range(3):
        r=ok(["dotnet",host,managed/"RyuPy.Runtime.dll",managed/"entry.dll"])
        assert not r.stderr
        lines=r.stdout.decode().splitlines();assert lines[0]=="identity" and len(lines)==4
        for index,line in enumerate(lines[1:]):
            tag,block,count,delta=line.split()
            assert (tag,int(block),int(count))==("ALLOC",index,300000) and int(delta)>=0
            rows.append(int(delta))
    alloc[arm]=rows
save("allocation.json",alloc)
assert max(alloc["R"])<=min(alloc["C"]),(alloc,"new per-call allocation")
print("ACTUAL_ALLOCATION_PROTECTED",json.dumps(alloc),flush=True)

def verify():
    same_source();verify_asset()
    for k,(app,empty,env) in targets.items():
        assert sha(app)==assets[k]["exe"] and list(empty.iterdir())==[]
        assert assets[k]["runtime"]==old_assets["RyuPy.Runtime.dll"]
        assert not any(key.startswith(("RYUPY_","DOTNET_EventPipe","LD_DEBUG")) for key in env)
    assert fixture["original"]==p_original.read_bytes()
LABELS="CRcr"
ORDERS=tuple("".join(LABELS[(x+k)%4] for x in (0,1,3,2)) for k in range(4))
assert len(set((a,b) for s in ORDERS for a,b in zip(s,s[1:])))==12
assert all(sorted(s)==sorted(LABELS) for s in zip(*ORDERS))
def schedule(N):
    # Four scored exposures: original, N,2N,3N per complete block. 1x driver checks outside.
    return [[(x*N,ORDERS[(k+x)%4]) for x in [(i+k)%4 for i in (0,1,3,2)]] for k in range(12)]
def stable(r):
    return len(r)>0 and min(r)>0 and max(r)<=min(r)*1.05
def interval(v):
    rng=random.Random(20261214)
    boot=sorted(med(rng.choices(v,k=len(v))) for _ in range(2000))
    return [boot[49],boot[1949]]
def gate(rows,N,metric,quiet,steady):
    # A/A tested BEFORE combining duplicate labels. No outlier removal.
    reasons=[]
    if not quiet:reasons.append('host')
    doses=(N,N*2,N*3) if steady else (0,)
    def series(label,n):return [r[n][label][metric] for r in rows]
    def split(v,flag):
        return [med(x for x,b in zip(v,flag) if b==t) for t in (True,False)]
    def drift(v,n):
        return stable([med(v[:6]),med(v[6:])]) and stable(split(v,[
         list(r[n]).index('C')<list(r[n]).index('R') for r in rows]))
    for n in doses:
        for arm in "CR":
            a,b=series(arm,n),series(arm.lower(),n)
            if min(a+b)<(10000 if metric!='hwm_kib' else 1):
                reasons.append(f'{arm}/{n}:floor')
                continue
            if not stable([1,med(x/y for x,y in zip(a,b))]):reasons.append(f'{arm}/{n}:AA')
            if not all(drift(z,n) for z in (a,b)):reasons.append(f'{arm}/{n}:drift')
        if min(series('C',n))>0 and not drift([x/y for x,y in zip(series('R',n),series('C',n))],n):
            reasons.append(f'{n}:ratio-drift')
    def pair(label):
        if not steady:return series(label,0)
        a,b,c=[series(label,n) for n in doses]
        x=[(j-i)/N for i,j in zip(a,b)]
        y=[(j-i)/N for i,j in zip(b,c)]
        if min(x+y)<=0 or not stable([med(x),med(y)]):reasons.append(label+':linearity')
        if metric=='user_us' and min(med(x),med(y))*N<250000:reasons.append(label+':short')
        return [(i+j)/2 for i,j in zip(x,y)]
    values={k:pair(k) for k in LABELS}
    if steady:
        for arm in "CR":
            a,b=values[arm],values[arm.lower()]
            if min(a+b)<=0 or not stable([1,med(x/y for x,y in zip(a,b))]):reasons.append(arm+':AA-slope')
            if not all(drift(z,N) for z in (a,b)):reasons.append(arm+':slope-drift')
    ratio=[x/y for x,y in zip(values['R'],values['C']) if y>0 and x>0]
    if len(ratio)!=12 or not drift(ratio,doses[0]):reasons.append('ratio')
    if reasons:return dict(refused=reasons,result=None)
    delta=[x-y for x,y in zip(values['R'],values['C'])]
    return dict(refused=[],result={k:[med(v),*interval(v)] for k,v in
                      dict(C=values['C'],R=values['R'],R_over_C=ratio,R_minus_C=delta).items()})

class Refused(Exception): pass
def expired(*args):raise TimeoutError("child time limit")
signal.signal(signal.SIGALRM,expired)
def trial(n,label):
    arm=label.upper();kind='original' if n==0 else 'repeat';argv=[] if n==0 else [str(n)]
    executable,cwd,child_env=targets[arm,kind];cmd=[executable,*argv]
    want=expected['original']*(n or 1)
    assert not any(k.startswith(('RYUPY_','DOTNET_EventPipe','LD_DEBUG')) for k in child_env)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        d=P(tmp);out=d/'out';err=d/'err'
        with open('/dev/null','rb') as stdin,out.open('wb') as stdout,err.open('wb') as stderr:
            fds=[(os.POSIX_SPAWN_DUP2,f.fileno(),i) for i,f in enumerate((stdin,stdout,stderr))]
            old=os.getcwd();os.chdir(cwd)
            try:
                start=time.monotonic_ns()
                pid=os.posix_spawn(str(cmd[0]),list(map(str,cmd)),child_env,file_actions=fds,setpgroup=0,setsigdef=(signal.SIGPIPE,))
                signal.alarm(60)
                try:
                    state=os.waitid(os.P_PID,pid,os.WEXITED|os.WNOWAIT)
                    end=time.monotonic_ns()
                except TimeoutError:
                    os.killpg(pid,signal.SIGKILL);os.wait4(pid,0);raise
                finally:signal.alarm(0)
                assert state.si_pid==pid
                try:io={x:int(y) for x,y in (s.split(':') for s in P(f'/proc/{pid}/io').read_text().splitlines())}
                except (OSError,ValueError):io=None
                child,status,u=os.wait4(pid,0)
            finally:os.chdir(old)
            assert child==pid and status==0,(label,n,status,err.read_bytes()[-1000:])
            try:os.killpg(pid,0)
            except ProcessLookupError:pass
            else:raise RuntimeError('worker still present')
        actual=out.read_bytes();error=err.read_bytes()
        assert actual==want and error==b'',(label,n,len(actual),H(actual),len(error),H(error))
        return dict(pid=pid,exit=status,stdout_B=len(actual),sha=H(actual),stdout_hex=actual.hex(),stderr_B=len(error),stderr_hex=error.hex(),wall_us=(end-start)/1000,
                    user_us=round(u.ru_utime*1e6),sys_us=round(u.ru_stime*1e6),cpu_us=round((u.ru_utime+u.ru_stime)*1e6),
                    io=io,minor=u.ru_minflt,major=u.ru_majflt,vol=u.ru_nvcsw,invol=u.ru_nivcsw)
# All actual prerequisites and uninstrumented correctness/loader proof are finished before pinning.
# This is the same process and host for fresh screen, unscored pilot and (if qualified) all formal cells.
verify()
CORE=min(os.sched_getaffinity(0));allowed=sorted(os.sched_getaffinity(0))
os.sched_setaffinity(0,{CORE})
save('host-identity.json',{'allowed_before':allowed,'core':CORE,'clock':time.get_clock_info('monotonic').resolution,'cpu':next(l for l in P('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name')),'kernel':os.uname().release,'clock_ticks':os.sysconf('SC_CLK_TCK')})
points=[]
def host_point(tag,host_log):
    p=snapshot(CORE);points.append(p)
    print(json.dumps({'tag':tag,'snapshot':p}),file=host_log,flush=True)
    if len(points)>=2:
        try:check(points,CORE)
        except (KeyError,TypeError,ValueError,AssertionError,IndexError,AttributeError) as e:raise Refused('host: '+str(e))
def run_row(order,kind,index,log):
    row={}
    for n,seq in order:
        block={}
        for label in seq:
            r=trial(n,label);print(json.dumps({'phase':kind,'block':index,'dose':n,'label':label,'trial':r}),file=log,flush=True)
            block[label]=r
            if not 20000<=r['user_us']<=15000000:
                raise Refused(f'{kind}: duration outside 20ms..15s user, dose={n}, label={label}')
        row[n]=block
    return row

stage='initial host screen'
try:
    with (out/'host-snapshots.jsonl').open('x') as host_log,(out/'pilot-raw.jsonl').open('x') as pilot_log:
        host_point('initial-a',host_log);time.sleep(.25);host_point('initial-b',host_log)
        stage='unscored three-group precision pilot'
        p_order=((0,1,3,2),(1,2,0,3),(2,3,1,0))
        p_rows=[]
        for k,order in enumerate(p_order):
            seq=[(d,''.join(LABELS[(i+k+d)%4] for i in p_order[0])) for d in order]
            row=run_row(seq,'pilot',k,pilot_log);p_rows.append(row)
            host_point('pilot-'+str(k),host_log);save('pilot-'+str(k)+'.json',row)
        try:decision=pilot(p_rows)
        except ValueError as e:raise Refused('pilot: '+str(e))
        print('FORMAL_UNSCORED_PILOT_ELIGIBLE',decision,flush=True)
        verify();host_point('pre-formal',host_log)
        stage='formal twelve-block qualification'
        schedule0=schedule(1);save('formal-schedule.json',schedule0)
        rows=[]
        with (out/'formal-raw.jsonl').open('x') as log:
            for k,order in enumerate(schedule0):
                row=run_row(order,'formal',k,log);rows.append(row)
                host_point('formal-'+str(k),host_log);save('formal-'+str(k)+'.json',row)
        verify();host_point('final',host_log)
        stage='strict 51e3 gate'
        results={scope:{metric:gate(rows,1,metric,True,steady) for metric in ('user_us','cpu_us','wall_us')} for scope,steady in [('original',False),('repeated_per_job',True)]}
        reasons={scope:{metric:row['refused'] for metric,row in m.items() if row['refused']} for scope,m in results.items()}
        failed=any(v for v in reasons.values())
        if failed:
            save('gate-refusal.json',{'stage':stage,'refused':reasons,'result':None,'scope':'natural untouched calls.py only'})
            raise Refused('one or more exact original/slope CPU or wall gates refused: '+json.dumps(reasons))
        upper={scope:{metric:row['result']['R_over_C'][2] for metric,row in m.items()} for scope,m in results.items()}
        if any(r>1.05 for m in upper.values() for r in m.values()):
            save('protection-refusal.json',{'upper':upper,'threshold':1.05,'result':None})
            print('FORMAL_NO_SCORE','noninferiority upper bound exceeded',flush=True)
            sys.exit(76)
        save('qualified-result.json',{'scope':'only untouched calls.py under explicit same Runtime asset','metrics':results,'no_RSS':True,'old':base,'new':product,'common_asset':address})
        print('FORMAL_SCOPED_NONINFERIOR',json.dumps(results),flush=True)
except (Refused,TimeoutError,OSError,KeyError,TypeError,ValueError,AssertionError,IndexError,AttributeError) as e:
    save('refused.json',{'stage':stage,'reason':str(e),'result':None,'no_RSS':True})
    print('FORMAL_NO_SCORE',stage,str(e),flush=True)
    sys.exit(75)
