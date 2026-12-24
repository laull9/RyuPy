"""One prospective real public GitHub activity ranking macro qualification.
Never rescores 49261058714, no profiler, no RSS claim or artificial workload change on rejection.
"""
import hashlib,json,os,pathlib,platform,random,re,shutil,signal,statistics,stat,subprocess as sp,sys,tempfile,time
from urllib.parse import urlparse
from screen import snapshot,check,pilot
P=pathlib.Path;root=P.cwd();harness=P(__file__).resolve().parent
sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
from manifest_verify import image_header
import fetch_projects
assert sys.platform=='linux' and platform.machine()=='x86_64' and __debug__
BASE='72aa23da344f6bd08b9663d7e0ab9a41af8a050b'
TREE='63eae2d82557fdced51babdcb36d82a52eae8639'
WORK=P(os.environ['WORKROOT']);top=WORK/'timing';top.mkdir()
OUT=WORK/'receipts';OUT.mkdir();H=lambda b:hashlib.sha256(b).hexdigest()
med=statistics.median
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
def invoke(cmd,cwd,e,limit=900):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def save(name,value):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,sort_keys=True)
def sha(p):return H(p.read_bytes())
def files(p):return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'error':r.stderr.decode('utf-8','backslashreplace')[-1000:]}
def expect(r,output):assert (r.returncode,r.stdout,r.stderr)==(0,output,b''),receipt(r)
def git(p,*args):r=invoke(['git',*args],p,env,30);assert r.returncode==0;return r.stdout
assert git(root,'rev-parse','HEAD').strip().decode()==BASE and git(root,'rev-parse','HEAD^{tree}').strip().decode()==TREE
assert not git(root,'status','--porcelain','--untracked-files=no')
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for ver,path in cpbins.items():
    r=invoke([path,'-IS','-c','import platform,sys; print(sys.implementation.name,platform.python_version())'],top,env,30)
    assert (r.returncode,r.stdout.strip().decode(),r.stderr)==(0,'cpython '+ver,b'')
cli=root/'target/release/ryupy';assert cli.is_file()
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[x for x in payload.read_text(encoding='utf-8').splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
embedded_path=json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
embedded=P(embedded_path)
assert embedded.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
runtime_sha=sha(embedded)
lock={}
for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        name,ver,filename,digest,url=line.split('\t');lock[name,ver]=(filename,digest,url)
filename,digest,url=lock['sortedcontainers','2.4.0']
assert digest=='25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88' and filename=='sortedcontainers-2.4.0.tar.gz' and urlparse(url).hostname=='files.pythonhosted.org'
_,rows=load_inputs(root);row,=[r for r in rows if r['id']=='sortedcontainers']
oracle_src=top/'oracle';oracle_src.mkdir();locked=oracle_src/'locked';(locked/'_dist').mkdir(parents=True)
archive=locked/'_dist'/filename
assert fetch_projects.download(url,archive)==digest
fetch_projects.extract(archive,locked/'sortedcontainers-2.4.0');audit_sources(root,locked,[row])
oracle_incs=source_dirs([row],locked)
# Exact non-timing freeze of the complete predetermined historical hour.
frozen_lock=json.loads((harness/'dataset-lock.json').read_text(encoding='utf-8'))
actual_lock_dir=P(os.environ['GH_ARCHIVE_LOCK_DIR'])
assert json.loads((actual_lock_dir/'dataset-lock.json').read_text(encoding='utf-8'))==frozen_lock
assert frozen_lock['timing_performed'] is False and frozen_lock['records']==280408 and frozen_lock['distinct_repo_ids']==120976
assert frozen_lock['archive_sha256']=='c9b23da11fc00197586e0bf6f72aec425abdc201a8fedccee676bd670e427f2d'
data_dir=top/'data';data_dir.mkdir()
data=(actual_lock_dir/'repo_ids.tsv').read_bytes()
assert len(data)==2787877 and H(data)=='84e8d23c96521d1bb9b7e6790376eb1167e139251ac49f1b139edd6420d91256'
assert H(data)==frozen_lock['projection_sha256'] and len(data)==frozen_lock['projection_bytes']
assert data.endswith(b'\n') and data.count(b'\n')==280408
assert all(x.isdigit() and int(x)>0 for x in data.splitlines())
(data_dir/'repo_ids.tsv').write_bytes(data)
ORIGINAL='''from sortedcontainers import SortedList
counts = {}
ranking = SortedList()
with open("repo_ids.tsv", "r", encoding="ascii") as stream:
    for line in stream:
        repo = int(line)
        old = counts.get(repo, 0)
        if old:
            ranking.remove((old, repo))
        new = old + 1
        counts[repo] = new
        ranking.add((new, repo))
for count, repo in ranking:
    print(repo, count)
'''.encode('utf-8')
lines=ORIGINAL.decode('utf-8').splitlines(keepends=True);assert lines[0]=='from sortedcontainers import SortedList\n'
REPEATED=(lines[0]+'import sys\nfor batch in range(int(sys.argv[1])):\n'+''.join('    '+line for line in lines[1:])).encode('utf-8')
(oracle_src/'entry.py').write_bytes(ORIGINAL);(oracle_src/'repeat.py').write_bytes(REPEATED)
neutral=top/'neutral';neutral.mkdir();(neutral/'tmp').mkdir()
clean={'PATH':'','HOME':str(neutral),'TMPDIR':str(neutral/'tmp'),'TEMP':str(neutral/'tmp'),'TMP':str(neutral/'tmp'),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0'}
cp_env=dict(clean,PYTHONPATH=os.pathsep.join(map(str,oracle_incs)))
refs={}
for ver,cp in cpbins.items():
    r=invoke([cp,'-SB',oracle_src/'entry.py'],data_dir,cp_env)
    assert r.returncode==0 and r.stdout and r.stderr==b'',receipt(r)
    refs[ver]=r.stdout;print('FORMAL_COHORT_CP',ver,receipt(r),flush=True)
assert refs['3.9.25']==refs['3.12.13']
oracle=refs['3.12.13'];(OUT/'oracle.raw.stdout').write_bytes(oracle)
from collections import Counter
actual_counts=Counter(map(int,data.splitlines()))
assert len(actual_counts)==120976 and sum(actual_counts.values())==280408
independent=''.join(f'{repo} {count}\n' for count,repo in sorted((count,repo) for repo,count in actual_counts.items())).encode('ascii')
assert oracle==independent, 'independent full exact rank verification differs'
for ver,cp in cpbins.items():
    for n in (1,2,3):expect(invoke([cp,'-SB',oracle_src/'repeat.py',str(n)],data_dir,cp_env),oracle*n)
native_src=top/'native-source';shutil.copytree(oracle_src,native_src)
audit_sources(root,native_src/'locked',[row]);native_incs=source_dirs([row],native_src/'locked')
targets={}
for label in ('entry','repeat'):
    for mode in ('jit','aot'):
        path=native_src/(label+'.py');out=native_src/(label+'-'+mode)
        args=[cli,'--native','build',path,'-o',out,*[x for p in native_incs for x in ('-I',p)]]
        if mode=='aot':args+=['--aot']
        p=invoke(args,native_src,env,1200);print('FORMAL_COHORT_BUILD',label,mode,receipt(p),flush=True);assert p.returncode==0
        dist=out/(label+'.dist') if mode=='aot' else out;exe=dist/label;assert exe.is_file()
        image_header(exe,'linux-x64');assert not any(p.name=='cpython-provider.json' or p.name.lower().startswith(('libpython','ryupy.cpython')) for p in dist.rglob('*'))
        if mode=='aot':
            assert not any(p.suffix in ('.py','.pyc','.pyd') for p in dist.rglob('*'))
            rsp,=out.rglob('*.ilc.rsp');runtime_paths=[]
            for line in rsp.read_text(encoding='utf-8-sig').splitlines():
                if line.strip().startswith('-r:'):
                    p=P(line.strip()[3:].strip('"'))
                    if p.name=='RyuPy.Runtime.dll':runtime_paths.append(p)
            runtime,=runtime_paths;assert (label+'.dll').encode() in rsp.read_bytes()
        else:runtime,=dist.rglob('RyuPy.Runtime.dll')
        assert sha(runtime)==runtime_sha
        relocated=top/('moved-'+label+'-'+mode);shutil.copytree(dist,relocated);targets[label,mode]=relocated/label
        print('FORMAL_COHORT_PRODUCT',label,mode,sha(exe),runtime_sha,flush=True)
shutil.rmtree(native_src);assert not native_src.exists()
aot_env=dict(clean,PYTHONHOME='/absent',DOTNET_ROOT='/absent')
jit_env=dict(clean,DOTNET_ROOT=str(P(shutil.which('dotnet')).resolve().parent))
for label in ('entry','repeat'):
    for mode in ('jit','aot'):
        for n in ((1,) if label=='entry' else (1,2,3)):
            args=[] if label=='entry' else [str(n)]
            r=invoke([targets[label,mode],*args],data_dir,jit_env if mode=='jit' else aot_env)
            expect(r,oracle*n);print('FORMAL_COHORT_MOVED',label,mode,n,receipt(r),flush=True)
    # Independent loader audit, never part of a timed trial.
    r=invoke([targets[label,'aot'],*([] if label=='entry' else ['1'])],data_dir,dict(aot_env,LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(top/('ld-'+label))))
    expect(r,oracle);ld=list(top.glob('ld-'+label+'.*'));assert ld and all(p.stat().st_size>0 for p in ld)
    assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
frozen={'data':files(data_dir),'oracle':files(oracle_src),'products':{str(p.parent):files(p.parent) for p in targets.values()},'cli':sha(cli),'cpbins':{ver:sha(p) for ver,p in cpbins.items()},'runtime':runtime_sha}
def verify():
    assert git(root,'rev-parse','HEAD').strip().decode()==BASE and git(root,'rev-parse','HEAD^{tree}').strip().decode()==TREE
    assert not native_src.exists() and files(data_dir)==frozen['data'] and files(oracle_src)==frozen['oracle']
    assert all(files(P(p))==v for p,v in frozen['products'].items())
    assert sha(cli)==frozen['cli'] and all(sha(cpbins[v])==h for v,h in frozen['cpbins'].items())
save('identity.json',{'product':BASE,'tree':TREE,'sortedcontainers_archive_sha':digest,'fixed_natural_data':frozen_lock,'input_artifact':17750249941,'original_entry_sha':H(ORIGINAL),'repeated_driver_sha':H(REPEATED),'oracle_sha':H(oracle),'oracle_B':len(oracle),'frozen':frozen,'N':1,'primary':'CP3.12.13 versus native Linux directory AOT, CP3.9.25 semantic only','no_hwm':True})
print('FORMAL_COHORT_FIXED_INPUT',frozen_lock['records'],frozen_lock['distinct_repo_ids'],H(data),H(ORIGINAL),H(oracle),flush=True)

# This exact scoring function and Latin schedule are from 51e3e4bb stock charge.py;
# screening is the stricter initial-cgroup screen from 80490b7. No old run is read.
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
    arm=label.upper();kind='entry' if n==0 else 'repeat';argv=[] if n==0 else [str(n)]
    cmd=[cpbins['3.12.13'],'-SB',oracle_src/(kind+'.py'),*argv] if arm=='C' else [targets[kind,'aot'],*argv]
    child_env=cp_env if arm=='C' else aot_env;want=oracle*(n or 1)
    assert not any(k.startswith(('RYUPY_','DOTNET_EventPipe','LD_DEBUG')) for k in child_env)
    with tempfile.TemporaryDirectory(dir=top) as tmp:
        d=P(tmp);out=d/'out';err=d/'err'
        with open('/dev/null','rb') as stdin,out.open('wb') as stdout,err.open('wb') as stderr:
            fds=[(os.POSIX_SPAWN_DUP2,f.fileno(),i) for i,f in enumerate((stdin,stdout,stderr))]
            old=os.getcwd();os.chdir(data_dir)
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
        return dict(pid=pid,exit=status,stdout_B=len(actual),sha=H(actual),stderr_B=len(error),wall_us=(end-start)/1000,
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
    with (OUT/'host-snapshots.jsonl').open('x') as host_log,(OUT/'pilot-raw.jsonl').open('x') as pilot_log:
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
        with (OUT/'formal-raw.jsonl').open('x') as log:
            for k,order in enumerate(schedule0):
                row=run_row(order,'formal',k,log);rows.append(row)
                host_point('formal-'+str(k),host_log);save('formal-'+str(k)+'.json',row)
        verify();host_point('final',host_log)
        stage='strict 51e3 gate'
        results={scope:{metric:gate(rows,1,metric,True,steady) for metric in ('user_us','cpu_us','wall_us')} for scope,steady in [('original',False),('repeated_per_job',True)]}
        reasons={scope:{metric:row['refused'] for metric,row in m.items() if row['refused']} for scope,m in results.items()}
        failed=any(v for v in reasons.values())
        if failed:
            save('gate-refusal.json',{'stage':stage,'refused':reasons,'result':None,'scope':'fixed public GitHub activity hour only'})
            raise Refused('one or more exact original/slope CPU or wall gates refused: '+json.dumps(reasons))
        save('qualified-result.json',{'scope':'original public GitHub repo-activity 280408-event hour only; repeated validates precision, no global claim','metrics':results,'no_RSS':True,'product':BASE})
        print('FORMAL_SCOPED_QUALIFIED',json.dumps(results),flush=True)
except (Refused,TimeoutError,OSError,KeyError,TypeError,ValueError,AssertionError,IndexError,AttributeError) as e:
    save('refused.json',{'stage':stage,'reason':str(e),'result':None,'no_RSS':True})
    print('FORMAL_NO_SCORE',stage,str(e),flush=True)
    sys.exit(75)
