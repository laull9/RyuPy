"""Scored children are plain execs, never samples or stats. No other thread reaps."""
import hashlib,json,os,random,signal,statistics,sys,tempfile,time
from pathlib import Path

assert __debug__ and sys.platform=="linux"
OUT=Path(sys.argv[1]).resolve()
med=statistics.median
# Need every label once, and all directed transitions; form rows from [0,1,3,2].
LABELS="CRcr"
ORDERS=tuple("".join(LABELS[(x+k)%4] for x in (0,1,3,2)) for k in range(4))
assert len(set((a,b) for s in ORDERS for a,b in zip(s,s[1:])))==12
assert all(sorted(s)==sorted(LABELS) for s in zip(*ORDERS))
def save(p,v):
    with (OUT/p).open("x") as fd:json.dump(v,fd,indent=1)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def files(path):
    return {str(f.relative_to(path)):sha(f) for f in path.rglob('*') if f.is_file()}
def expired(*args):raise TimeoutError("child time limit")
signal.signal(signal.SIGALRM,expired)
def snapshot():
    saved={"pin":sorted(os.sched_getaffinity(0))}
    root=Path('/sys/fs/cgroup')
    rel=Path('/proc/self/cgroup').read_text().splitlines()
    group=next(line[3:] for line in rel if line.startswith('0::'))
    cg=(root/group.lstrip('/')).resolve()
    assert cg.is_relative_to(root.resolve())
    saved['cgroup']=group
    stats=Path('/proc/stat').read_text().splitlines()
    saved['steal']={k:int(row.split()[8]) for k in ('cpu','cpu'+str(CORE)) for row in stats if row.startswith(k+' ')}
    values={}
    while True:
        entry={p.name:p.read_text().strip() for p in (cg/'cpu.max',cg/'cpu.stat',cg/'cpuset.cpus.effective') if p.exists()}
        values[str(cg)]=entry
        if cg==root:break
        cg=cg.parent
    saved['quota']=values
    return saved
def noise(s):
    assert s['pin']==[CORE] and len(s['steal'])==2
    key=[s['steal'],s['cgroup']]
    for cg,d in s["quota"].items():
        stats={x:int(y) for x,y in (l.split() for l in d["cpu.stat"].splitlines())}
        key.append((cg,d['cpu.max'],d.get('cpuset.cpus.effective'),stats['nr_throttled'],stats['throttled_usec']))
    return key
def clean(points):
    try:return all(noise(s)==noise(points[0]) for s in points)
    except (KeyError,ValueError,AssertionError):return False
def trial(unit,n,label):
    arm=label.upper()
    item=unit["expected"][str(n)]
    cmd=unit["cmd"][arm]+item["argv"]
    d=Path(unit["dest"])
    src=d/f"stdin-{n}"
    assert sha(src)==item["input_sha"]
    with tempfile.TemporaryDirectory(dir=d) as temp:
        cwd=Path(temp)
        with src.open('rb') as stdin,(cwd/'out').open('wb') as stdout,(cwd/'err').open('wb') as stderr:
            fds=[(os.POSIX_SPAWN_DUP2,f.fileno(),i) for i,f in enumerate((stdin,stdout,stderr))]
            old=os.getcwd()
            os.chdir(cwd)
            try:
                start=time.monotonic_ns()
                pid=os.posix_spawn(cmd[0],cmd,unit["env"][arm],file_actions=fds,setpgroup=0,setsigdef=(signal.SIGPIPE,))
                signal.alarm(60)
                try:
                    state=os.waitid(os.P_PID,pid,os.WEXITED|os.WNOWAIT)
                    end=time.monotonic_ns()
                except TimeoutError:
                    os.killpg(pid,signal.SIGKILL);os.wait4(pid,0);raise
                finally:signal.alarm(0)
                assert state.si_pid==pid
                try:io={x:int(y) for x,y in (s.split(':') for s in Path(f'/proc/{pid}/io').read_text().splitlines())}
                except (OSError,ValueError):io=None
                child,status,u=os.wait4(pid,0)
            finally:os.chdir(old)
            assert child==pid and status==0,(cmd,status,(cwd/'err').read_bytes()[-1000:])
            try:os.killpg(pid,0)
            except ProcessLookupError:pass
            else:raise RuntimeError("worker still present")
        assert not (cwd/'err').stat().st_size
        if item['file']:assert not (cwd/'out').stat().st_size
        output=cwd/(item['file'] or 'out')
        assert set(os.listdir(cwd))=={'out','err',output.name}
        digest=sha(output)
        assert output.stat().st_size==item['length'] and digest==item['hash']
        return dict(pid=pid,exit=status,sha=digest,wall_us=(end-start)/1000,
             user_us=round(u.ru_utime*1e6),sys_us=round(u.ru_stime*1e6),cpu_us=round((u.ru_utime+u.ru_stime)*1e6),
             hwm_kib=u.ru_maxrss,io=io,minor=u.ru_minflt,major=u.ru_majflt,vol=u.ru_nvcsw,invol=u.ru_nivcsw)
def control_hwm():
    p=os.posix_spawn("/usr/bin/true",["/usr/bin/true"],{},setpgroup=0)
    c,status,u=os.wait4(p,0)
    assert c==p and status==0
    return u.ru_maxrss

def verify(units):
    for unit in units:
        d=Path(unit['dest'])
        assert not (d/'source').exists() and not (d/'managed').exists()
        assert files(d/'oracle')==unit['oracle']
        assert files(Path(unit['cmd']['R'][0]).parent)==unit['frozen']
        assert sha(Path(unit['cmd']['C'][0]))==oracle
def schedule(N):
    # Four scored exposures: original, N,2N,3N per complete block. 1x driver checks outside.
    return [[(x*N,ORDERS[(k+x)%4]) for x in [(i+k)%4 for i in (0,1,3,2)]] for k in range(12)]
def measure(name,units,N):
    verify(units)
    schedule0=schedule(N)
    save(name+'-schedule.json',schedule0)
    floor0=control_hwm()
    setup={a:trial(units[1],1,a) for a in LABELS}
    save(name+'-driver1.json',setup)
    for a in LABELS:trial(units[0],1,a)
    points=[snapshot()]
    rows=[]
    with (OUT/(name+'-raw.jsonl')).open("x") as log:
        for idx,order in enumerate(schedule0):
            row={}
            for n,seq in order:
                unit=units[int(bool(n))]
                block={}
                for label in seq:
                    block[label]=trial(unit,n or 1,label)
                    print(json.dumps([idx,n,label,block[label]]),file=log,flush=True)
                row[n]=block
            rows.append(row)
            points.append(snapshot())
            print(name,idx,"noise_clean",clean(points),flush=True)
            save(f"{name}-{idx}.json",dict(start=points[-2],end=points[-1],rows=row))
    verify(units)
    return rows,clean(points),[floor0,control_hwm()]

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

def main():
    start=dict(allowed=sorted(os.sched_getaffinity(0)),clock=time.get_clock_info('monotonic').resolution,
               cpumodel=next(l for l in Path('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name')),
               kernel=os.uname().release,clock_ticks=os.sysconf("SC_CLK_TCK"))
    os.sched_setaffinity(0,{CORE})
    start['before']=snapshot()
    save('host.json',start)
    report={}
    for name,units in plan['units'].items():
        N=plan['sizes'][name]
        rows,quiet,floor=measure(name,units,N)
        result=dict(hwm_floor=floor,quiet=quiet,original={},repeated_per_job={},hwm={},promotion=False)
        for key in ('user_us','cpu_us','wall_us','sys_us'):
            result['original'][key]=gate(rows,N,key,quiet,False)
            result['repeated_per_job'][key]=gate(rows,N,key,quiet,True)
        # Peak KiB for each whole process only, NEVER divide/subtract maxima.
        for dose in (0,N,2*N,3*N):
            result['hwm'][dose]=gate([{0:r[dose]} for r in rows],N,'hwm_kib',quiet,False)
            if min(r[dose][a]["hwm_kib"] for r in rows for a in LABELS)<=max(floor):
                result["hwm"][dose]=dict(refused=["spawn-HWM-floor"],result=None)
        save(name+"-result.json",result)
        report[name]=result
    save("overall.json",report)
    # Fail closed on either primary scope; independently qualified cells retain own receipts.
    assert all(r[scope]['user_us']['result'] for r in report.values() for scope in ("original","repeated_per_job")), "primary scope(s) refused, see rows"

if __name__=="__main__":
    CORE=min(os.sched_getaffinity(0))
    plan=json.loads((OUT/"units.json").read_bytes())
    oracle=json.loads((OUT/'identity.json').read_bytes())['oracle']['312']
    main()
