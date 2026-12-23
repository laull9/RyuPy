# 同宿主执行私有 A/B：未触碰的业务入口、交错新进程、累计托管分配与独立的 RSS 精度门。
import hashlib,json,os,pathlib,shutil,statistics,subprocess as sp,sys,tempfile
from types import SimpleNamespace
P=pathlib.Path;w=P(os.environ['GITHUB_WORKSPACE']);trans={k:w/arm for k,arm in [('A','stock'),('B','candidate')]};env0=dict(os.environ)
sys.path.insert(0,str(trans['A']/'tests'))
from run_projects_onefile import source_dirs,load_inputs,audit_sources,verified_native
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
_,rows=load_inputs(trans['A']);packages=trans['A']/'third_party/projects';tmp=P(os.environ['RUNNER_TEMP']);top=tmp/'pairs';top.mkdir()
rusage=tmp/'wait-one';page=tmp/'touch-pages'; order='ABBA'+'BAAB'+'ABBA'+'BAAB'; records=[]
def argv_run(cmd,cwd,env,oracle=None):
    r=sp.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=300)
    if oracle is not None:assert (r.returncode,r.stdout,r.stderr)==oracle,(cmd,r.returncode,r.stdout[-600:],r.stderr[-1600:],oracle)
    else:assert r.returncode==0,(cmd,r.stderr[-1800:])
    return r
def mem_run(cmd,cwd,env,oracle):
    folder=P(tempfile.mkdtemp(dir=top));file=folder/'wait4';r=argv_run([rusage,file,*cmd],cwd,env,oracle)
    # 探针以 O_EXCL 创建；报子进程 wait4 自身的 KiB，不取父进程和子孙的累计量。
    kb=int(file.read_text());assert kb>=0;file.unlink();folder.rmdir();return kb
cal={m:[mem_run([page,str(m)],top,env0,(0,b'',b'')) for _ in range(5)] for m in (1,12)}
cal_ok=min(cal[12])-max(cal[1])>=8*1024 and max(cal[12])-min(cal[1])<=15*1024
print('RSS_PREFLIGHT',cal_ok,cal,flush=True)
def sample(pairs,mode,folder,oracle):
    alloc={'A':[],'B':[]};rss={'A':[],'B':[]}
    for arm in 'AB':cmd,env=pairs[arm];argv_run(cmd,folder,env,oracle)
    for arm in order:
        cmd,env=pairs[arm];private=P(tempfile.mkdtemp(dir=top));stat=private/'stats'
        argv_run(cmd,folder,dict(env,RYUPY_STATS=str(stat)),oracle)
        assert list(private.iterdir())==[stat] and stat.stat().st_nlink==1
        d=json.loads(stat.read_bytes());assert isinstance(d['alloc_bytes'],int) and d['alloc_bytes']>0 and d['main_ms']>0 and (d['jit_methods']==0 if mode=='aot' else d['jit_methods']>0)
        alloc[arm].append(d['alloc_bytes']);shutil.rmtree(private)
    if mode=='aot':
        for arm in order[::-1]:
            cmd,env=pairs[arm];assert len(cmd)==1 and 'RYUPY_STATS' not in env
            rss[arm].append(mem_run(cmd,folder,env,oracle))
    a,b=map(lambda k:statistics.median(alloc[k]),'AB');delta=a-b
    variation=max(max(v)-min(v) for v in alloc.values());precise=delta>0 and variation<=max(8192,.05*delta)
    result=dict(alloc=alloc,delta_B=delta,material=bool(precise and delta>=131072 and delta/a>=.05))
    if mode=='aot':
        aa,bb=map(lambda k:statistics.median(rss[k]),'AB');rd=aa-bb
        span=max(max(v)-min(v) for v in rss.values())
        ok=cal_ok and min(min(x) for x in rss.values())>max(cal[1])+8192 and rd>=max(2048,.05*aa,2*span)
        result['rss_qualified']=ok
        if ok: result['rss_KiB']=rss
    return result
for ident in ('tomli','sortedcontainers','pyfiglet','tabulate'):
    proj=next(row for row in rows if row['id']==ident);case=top/ident;case.mkdir();work=case/'inputs';work.mkdir();cwd=case/'cwd';cwd.mkdir()
    src=work/'locked';(src/'_dist').mkdir(parents=True);name=f"{proj['pypi']}-{proj['version']}";arc=name+'.tar.gz';shutil.copytree(packages/name,src/name);shutil.copyfile(packages/'_dist'/arc,src/'_dist'/arc)
    audit_sources(trans['A'],src,[proj]);includes=source_dirs([proj],src);args=[v for inc in includes for v in ('-I',str(inc))]
    cp_entry=trans['A']/'tests/projects'/proj['entry'];assert cp_entry.read_bytes()==(trans['B']/'tests/projects'/proj['entry']).read_bytes()
    env={k:v for k,v in env0.items() if not k.startswith('RYUPY_')};c=argv_run([sys.executable,'-BS',cp_entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(includes),PYTHONHASHSEED='0'));oracle=(0,c.stdout,c.stderr);assert c.stdout and not c.stderr
    jit={};aot={}; native={};sources={}
    for arm in 'AB':
        product=trans[arm];cli=product/'target/release/ryupy';d=work/arm;d.mkdir();entry=d/cp_entry.name;shutil.copyfile(cp_entry,entry)
        cache=case/('cache-'+arm);cache.mkdir();e=dict(env,XDG_CACHE_HOME=str(cache));sources[arm]=(cli,entry,d,e)
        jit[arm]=([cli,'--native','run',entry,*args],e)
    js=sample(jit,'jit',cwd,oracle)
    for arm in 'AB':
        cli,entry,d,e=sources[arm];out=d/'build'
        got=argv_run([cli,'--native','build',entry,'--aot','-o',out,*args],work,e)
        exe=verified_native(out,SimpleNamespace(name=entry.stem),got.stderr);dist=out/(entry.stem+'.dist');rel=exe.relative_to(dist)
        assert not any(p.name=='cpython-provider.json' or p.name.startswith('libpython') for p in dist.rglob('*'))
        assert any(b'RyuPy.Runtime.dll' in f.read_bytes() and (entry.stem+'.dll').encode() in f.read_bytes() for f in out.rglob('*.ilc.rsp'))
        moved=case/('moved-'+arm);shutil.copytree(dist,moved);native[arm]=H(moved/rel)
        aot[arm]=([moved/rel],{'PATH':'','LC_ALL':'C.UTF-8','HOME':str(cwd),'TMPDIR':str(cwd)})
    shutil.rmtree(work);assert not work.exists()
    ass=sample(aot,'aot',cwd,oracle)
    rec=dict(id=ident,source=H(cp_entry),pkg=proj['version'],cp=hashlib.sha256(c.stdout).hexdigest(),native=native,jit=js,aot=ass)
    print('SUPER_APP_PAIR',json.dumps(rec,sort_keys=True),flush=True);records.append(rec)
qual=sum(r['aot']['material'] for r in records);print('SUPER_APP_GATE',qual,len(records),'allocation-only; RSS only with its independent precision gate',flush=True)
