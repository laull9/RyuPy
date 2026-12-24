# 跨平台真实项目：固定 git 入口和锁定 sdist，两个独立 CP 与实际 ILC 产物逐字对比。
# 不屏蔽 SyntaxWarning，不以按行或换行归一化比较替代原始流；无包专用适配。
import hashlib,json,os,pathlib,platform,shutil,subprocess as sp,sys,base64,csv,io,re,stat,urllib.request,zipfile
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
from manifest_verify import image_header
win=False;rid='osx-arm64' if sys.platform=='darwin' else 'linux-x64';assert (sys.platform=='darwin' and platform.machine()=='arm64') or (sys.platform=='linux' and platform.machine()=='x86_64')
phase=sys.argv[1];assert phase in ('stock','diagnostic');top=P(os.environ['WORKROOT'])/('p-'+phase);top.mkdir();cli=root/'target/release'/('ryupy.exe' if win else 'ryupy')
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
cpbins={'3.12.13':sys.executable,'3.9.25':os.environ['CP39']}
H=lambda b:hashlib.sha256(b).hexdigest()
def invoke(cmd,cwd,e,limit):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
for ver,path in cpbins.items():
    r=invoke([path,'-IS','-c','import platform; print(platform.python_version())'],top,env,30)
    assert (r.returncode,r.stdout.strip().decode(),r.stderr)==(0,ver,b'')
_,rows=load_inputs(root);lock={}
for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        name,ver,file,digest,url=line.split('\t');lock[name,ver]=(file,digest,url)

def receipt(r):
    return dict(exit=r.returncode,stdout_B=len(r.stdout),stdout_sha=H(r.stdout),stderr_B=len(r.stderr),stderr_sha=H(r.stderr),error=r.stderr.decode('utf-8','backslashreplace')[-1000:])
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def worker_env(home,allow_path):
    home.mkdir(exist_ok=True);td=home/'tmp';td.mkdir(exist_ok=True)
    e={'PATH':os.environ['PATH'] if allow_path else '','HOME':str(home),'TMPDIR':str(td),'TEMP':str(td),'TMP':str(td),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0'}
    if win:
        for k in ['COMSPEC','WINDIR','SystemRoot']:
            if k in os.environ:e[k]=os.environ[k]
        for key,leaf in [('APPDATA','roaming'),('LOCALAPPDATA','local'),('USERPROFILE','profile')]:
            fd=home/leaf;fd.mkdir(exist_ok=True);e[key]=str(fd)
    return e


# This evidence-only run never times, samples pages, forces GC, or modifies any product setting.
receipts=top.parent/'receipts';receipts.mkdir(exist_ok=True);harness=P(__file__).resolve().parent
def dump(name,value):(receipts/(phase+'-'+name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def stats_check(path):
    assert path.is_file(),str(path)
    d=json.loads(path.read_bytes())
    for k in ('alloc_bytes','heap_bytes','gc0','gc1','gc2','jit_methods'):
        assert type(d[k]) in (int,float) and int(d[k])==d[k] and 0<=d[k]<2**53,(k,d[k])
    assert d['jit_methods']==0 and d['alloc_bytes']>0
    return d
def trace_parser():
    ts=top/'ReadGC';ts.mkdir(exist_ok=True);(ts/'Program.cs').write_bytes((harness/'ReadGC.cs').read_bytes())
    (ts/'ReadGC.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup><ItemGroup><PackageReference Include="Microsoft.Diagnostics.Tracing.TraceEvent" Version="[3.1.21]"/></ItemGroup></Project>')
    p=ts/'bin-out/ReadGC'
    if not p.is_file():
        r=invoke(['dotnet','build','-c','Release','-o','bin-out'],ts,env,300);assert r.returncode==0,(receipt(r),r.stdout.decode('utf-8','replace')[-4000:])
        sha512=json.loads((ts/'obj/project.assets.json').read_bytes())['libraries']['Microsoft.Diagnostics.Tracing.TraceEvent/3.1.21']['sha512']
        assert sha512=='/OrJFKaojSR6TkUKtwh8/qA9XWNtxLrXMqvEb89dBSKCWjaGVTbKMYodIUgF5deCEtmd6GXuRerciXGl5bhZ7Q=='
    return p
def observe_default_trace(target,cwd,e,case,oracle):
    trace=case/'actual-default.nettrace';st=case/'actual-default-stats.json'
    assert not trace.exists()
    trace_env=dict(e,RYUPY_STATS=str(st),DOTNET_EnableEventPipe='1',DOTNET_EventPipeConfig='Microsoft-Windows-DotNETRuntime:0x1:5',DOTNET_EventPipeOutputPath=str(trace),DOTNET_EventPipeCircularMB='64')
    proc=sp.Popen([target],cwd=cwd,env=trace_env,stdout=sp.PIPE,stderr=sp.PIPE)
    try: out,err=proc.communicate(timeout=900)
    except sp.TimeoutExpired:
        proc.kill();proc.communicate();raise
    assert (proc.returncode,out,err)==oracle,(proc.returncode,len(out),err[:1000])
    stats=stats_check(st);raw={'actual_pid':proc.pid,'trace_present':trace.is_file(),'trace_B':trace.stat().st_size if trace.is_file() else 0,'actual_stats':{k:stats[k] for k in ('alloc_bytes','heap_bytes','gc0','gc1','gc2','jit_methods')},'available':False}
    if not raw['trace_B']:
        raw['reason']='DEFAULT_NATIVE_AOT_TRACE_ABSENT_OR_EMPTY'
        return raw
    shutil.copy2(trace,receipts/(case.name+'-actual-default.nettrace'))
    try: parser=trace_parser()
    except Exception as exc:
        raw['reason']='TRACE_PARSER_BUILD_UNQUALIFIED';raw['error']=str(exc);return raw
    r=invoke([parser,trace],top,env,300)
    if r.returncode!=0 or r.stderr:
        raw['reason']='TRACE_PARSE_FAILED';raw['parse_receipt']=receipt(r);return raw
    try: data=json.loads(r.stdout)
    except ValueError as exc:
        raw['reason']='TRACE_PARSER_OUTPUT_UNQUALIFIED';raw['error']=str(exc);return raw
    raw['trace']=data
    if data['rawLost']!=0 or set(data['pids'])!={proc.pid} or not data['heap']:
        raw['reason']='GC_HEAP_EVENTS_NOT_QUALIFIED'
        return raw
    # GCStart/GCStop/GCHeapStats require same actual PID and no dropped events; not assumed complete from a trace's existence.
    depths=[x['payload'].get('Depth',x['payload'].get('depth')) for x in data['start']]
    counts=[len(depths),sum(x in ('1','2') for x in depths),sum(x=='2' for x in depths)]
    raw['depth_counts']=counts
    if any(x not in ('0','1','2') for x in depths) or counts!=[stats['gc0'],stats['gc1'],stats['gc2']] or len(data['start'])!=len(data['stop']) or len(data['heap'])!=len(data['stop']):
        raw['reason']='GC_EVENT_COVERAGE_NOT_QUALIFIED';return raw
    raw['available']=True;raw['meaning']='actual GCHeapStats events, sizes at completed GC only; not live peak or resident pages'
    return raw
def locked_sdists(ids,src):
    selected=[next(row for row in rows if row['id']==ident) for ident in ids]
    locked=src/'locked';(locked/'_dist').mkdir(parents=True)
    for row in selected:
        name,ver=row['pypi'],row['version'];filename,digest,url=lock[name,ver]
        assert filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
        archive=locked/'_dist'/filename;assert fetch_projects.download(url,archive)==digest
        fetch_projects.extract(archive,locked/f'{name}-{ver}')
    audit_sources(root,locked,selected)
    return source_dirs(selected,locked)

# Fixed actual data and original package inputs. No source hooks, repeated loops for load scaling,
# or changing the corpus based on a native outcome.
assert invoke(['git','rev-parse','HEAD'],root,env,30).stdout.strip().decode()=='72aa23da344f6bd08b9663d7e0ab9a41af8a050b'
assert invoke(['git','rev-parse','HEAD^{tree}'],root,env,30).stdout.strip().decode()=='63eae2d82557fdced51babdcb36d82a52eae8639'
tracked=invoke(['git','status','--porcelain','--untracked-files=no'],root,env,30).stdout.decode().splitlines()
assert tracked==([] if phase=='stock' else [' M runtime/RyuPy.Runtime/PyStats.cs']),tracked
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[x for x in payload.read_text(encoding='utf-8').splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
embedded_path=json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
embedded=P(embedded_path)
assert embedded.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve() and embedded.is_file()
runtime_sha=H(embedded.read_bytes())
stock_runtime='d2f9ad9938c6860e2b6fbf7b5f1cd068bf52e850d2b243bb682d92ffa003f6c7'
assert (runtime_sha==stock_runtime)==(phase=='stock'),(phase,runtime_sha)
print('ACTUAL_DIAGNOSTIC_RUNTIME_IDENTITY',phase,runtime_sha,flush=True)

def git_blob(data):return hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
def fixed_raw(repo,sha,path,size,blob):
    url=f'https://raw.githubusercontent.com/{repo}/{sha}/{path}'
    with urllib.request.urlopen(url,timeout=90) as response:
        assert urlparse(response.geturl()).hostname=='raw.githubusercontent.com'
        data=response.read(size+1)
    assert len(data)==size and git_blob(data)==blob,(repo,path,len(data),git_blob(data))
    print('FIXED_RAW_DATA',repo,sha,path,size,blob,H(data),flush=True)
    return data
# Previously frozen exact independent original Vega flight-route dataset.
flights=fixed_raw('vega/vega-datasets','5cae8813f3a088da2345bd6426dacb3291f85324','data/flights-3m.csv',5535530,'127a45c70b757185826504f89222195ae2159c52')
assert H(flights)=='f8d78857e2e74365f7d3df0582ce420b0e9fa096f416ccbd9074e0a2fcb03736'
assert flights.startswith(b'date,delay,distance,origin,destination\n') and len(flights.splitlines())==231084
locked_hour=json.loads((harness/'dataset-lock.json').read_text(encoding='utf-8'))
actual_dir=P(os.environ['GH_ARCHIVE_LOCK_DIR'])
assert json.loads((actual_dir/'dataset-lock.json').read_text(encoding='utf-8'))==locked_hour
assert locked_hour['records']==280408 and locked_hour['distinct_repo_ids']==120976 and locked_hour['timing_performed'] is False
assert locked_hour['archive_sha256']=='c9b23da11fc00197586e0bf6f72aec425abdc201a8fedccee676bd670e427f2d'
archive_ids=(actual_dir/'repo_ids.tsv').read_bytes()
assert len(archive_ids)==2787877 and H(archive_ids)=='84e8d23c96521d1bb9b7e6790376eb1167e139251ac49f1b139edd6420d91256'
assert archive_ids.count(b'\n')==280408 and archive_ids.endswith(b'\n')
dump('fixed-numeric-gharchive-input',locked_hour)
entries={
'gharchive-full-hour-ranking':'''from sortedcontainers import SortedList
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
''',
'flight-route-aggregation':'''with open("flights.csv","rb") as stream:
    raw=stream.read()
lines=iter(raw.decode("ascii").splitlines())
assert next(lines)=="date,delay,distance,origin,destination"
routes={}
total=0
for line in lines:
    date,delay,distance,origin,destination=line.split(",")
    delay=int(delay)
    distance=int(distance)
    key=(origin,destination)
    item=routes.get(key)
    if item is None:
        item=[0,0,0,0,delay,delay]
        routes[key]=item
    item[0]+=1
    item[1]+=delay
    item[2]+=distance
    if delay>0:
        item[3]+=1
    if delay>item[4]:
        item[4]=delay
    if delay<item[5]:
        item[5]=delay
    total+=1
assert total==231083
print(total,len(routes))
for route in sorted(routes):
    item=routes[route]
    print(route[0],route[1],item[0],item[1],item[2],item[3],item[4],item[5])
'''
}
# Each independently complete original output is a necessary prerequisite to profiling.
results={};frontiers=[]
for ident,entrytext in entries.items():
    stage='prepare';case=top/ident;case.mkdir();src=case/'src';src.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
    try:
        if ident=='gharchive-full-hour-ranking':
            incs=locked_sdists(['sortedcontainers'],src)
            (cwd/'repo_ids.tsv').write_bytes(archive_ids)
            assert H(entrytext.encode())=='f5f8545645f9776827922957f63cf2504a89a35b2f76ec5a885e0ddf04c537e3'
        else:
            assert ident=='flight-route-aggregation'
            incs=[];(cwd/'flights.csv').write_bytes(flights)
            assert H(entrytext.encode())=='f6ae1650ef709df9986ff44aa5c96bee5b2b1d3e1f05fda0cd1eeb0320a1eda0'
        entry=src/'entry.py';entry.write_bytes(entrytext.encode())
        stage='dual CP'
        refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,incs))),900) for ver,p in cpbins.items()}
        print('REAL_NONIO_CP',ident,{v:receipt(r) for v,r in refs.items()},flush=True)
        for ver,r in refs.items():(receipts/(phase+'-'+ident+'-CP-'+ver+'.out')).write_bytes(r.stdout);(receipts/(phase+'-'+ident+'-CP-'+ver+'.err')).write_bytes(r.stderr)
        assert eq(*refs.values()) and all(r.returncode==0 and r.stdout and not r.stderr for r in refs.values())
        oracle=(0,refs['3.12.13'].stdout,b'')
        if ident=='gharchive-full-hour-ranking':
            assert len(oracle[1])==1449263 and H(oracle[1])=='687fc9c6a666ecb3d29e239d215109fc96f4eb00b54000db31e0aafcdda7fa23'
        else: assert len(oracle[1])==22973 and H(oracle[1])=='9e1a1bcce2e48418aa7a9e0c84e7c1b2892a6ebac4fecc8d63b5d43e0b1cd893'
        targets={}
        for mode in ('aot',):
            stage='build '+mode
            out=src/mode;args=[cli,'--native','build',entry,'-o',out,*[x for p in incs for x in ('-I',p)]]
            if mode=='aot':args+=['--aot']
            built=invoke(args,src,env,1200);print('REAL_NONIO_BUILD',ident,mode,receipt(built),flush=True);assert built.returncode==0
            dist=out/'entry.dist' if mode=='aot' else out;exe=dist/'entry';assert exe.is_file()
            image_header(exe,rid)
            assert not any(p.name=='cpython-provider.json' or p.name.lower().startswith(('libpython','ryupy.cpython')) for p in dist.rglob('*'))
            if mode=='aot':
                assert not any(p.suffix in ('.py','.pyc','.pyd') for p in dist.rglob('*'))
                rsp,=out.rglob('*.ilc.rsp')
                paths=[]
                for line in rsp.read_text(encoding='utf-8-sig').splitlines():
                    if line.strip().startswith('-r:'):
                        p=P(line.strip()[3:].strip('"'))
                        if p.name=='RyuPy.Runtime.dll':paths.append(p)
                runtime,=paths;assert runtime.is_file() and b'entry.dll' in rsp.read_bytes()
            else: runtime,=dist.rglob('RyuPy.Runtime.dll')
            assert H(runtime.read_bytes())==runtime_sha
            move=case/('moved-'+mode);shutil.copytree(dist,move);targets[mode]=move/'entry'
            print('REAL_NONIO_PRODUCT',ident,mode,H(exe.read_bytes()),H(runtime.read_bytes()),flush=True)
        shutil.rmtree(src);assert not src.exists()
        mode_env={}
        for mode,target in targets.items():
            stage='relocated '+mode
            e=dict(clean)
            if mode=='jit':e['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
            mode_env[mode]=e;r=invoke([target],cwd,e,900)
            print('REAL_NONIO_MOVED',ident,mode,receipt(r),flush=True)
            (receipts/(phase+'-'+ident+'-'+mode+'.out')).write_bytes(r.stdout);(receipts/(phase+'-'+ident+'-'+mode+'.err')).write_bytes(r.stderr)
            assert (r.returncode,r.stdout,r.stderr)==oracle
        stage='AOT loader audit'
        aot=targets['aot'];r=invoke([aot],cwd,dict(mode_env['aot'],PYTHONHOME='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/'ld')),900)
        assert (r.returncode,r.stdout,r.stderr)==oracle
        ld=list(case.glob('ld.*'));assert ld and all(p.stat().st_size>0 for p in ld)
        assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
        stage='default native trace' if phase=='stock' else 'diagnostic last GC only'
        aot_env=dict(mode_env['aot'],PYTHONHOME='/absent',DOTNET_ROOT='/absent')
        if phase=='stock':
            note=observe_default_trace(aot,cwd,aot_env,case,oracle)
        else:
            values=[]
            for i in range(3):
                p=case/f'last-gc-{i}.json';r=invoke([aot],cwd,dict(aot_env,RYUPY_STATS=str(p)),900)
                assert (r.returncode,r.stdout,r.stderr)==oracle,receipt(r)
                assert p.is_file(),str(p)
                shutil.copy2(p,receipts/(ident+f'-diagnostic-stats-{i}.json'))
                d=stats_check(p)
                print('ACTUAL_LAST_GC_RAW_FIELDS',ident,i,json.dumps({k:d[k] for k in d if k.startswith('last_gc_') or k in ('alloc_bytes','heap_bytes','gc0','gc1','gc2','jit_methods')},sort_keys=True),flush=True)
                fields=('last_gc_index','last_gc_generation','last_gc_heap_bytes','last_gc_fragmented_bytes','last_gc_committed_bytes','last_gc_promoted_bytes','last_gc_pinned_objects','last_gc_compacted','last_gc_concurrent','last_gc_generation_count')
                for k in fields:
                    assert type(d[k]) in (int,float) and int(d[k])==d[k] and 0<=d[k]<2**53,(k,d[k])
                assert d['last_gc_index']>0 and d['last_gc_generation'] in (0,1,2) and d['last_gc_heap_bytes']>=d['last_gc_fragmented_bytes'] and d['last_gc_compacted'] in (0,1) and d['last_gc_concurrent'] in (0,1)
                assert 3<=d['last_gc_generation_count']<=8
                for j in range(int(d['last_gc_generation_count'])):
                    for suffix in ('size_before','fragmented_before','size_after','fragmented_after'):
                        k=f'last_gc_gen{j}_{suffix}';assert type(d[k]) in (int,float) and int(d[k])==d[k] and 0<=d[k]<2**53
                    assert d[f'last_gc_gen{j}_fragmented_before']<=d[f'last_gc_gen{j}_size_before'] and d[f'last_gc_gen{j}_fragmented_after']<=d[f'last_gc_gen{j}_size_after']
                values.append({k:d[k] for k in d if k.startswith('last_gc_') or k in ('alloc_bytes','heap_bytes','gc0','gc1','gc2','jit_methods')})
            note={'last_gc_at_exit_only':values,'meaning':'GC.GetGCMemoryInfo(Any) captured at ProcessExit, last completed GC. Committed is not RSS, heap minus fragmentation is not live peak, not measured speed or default product.'}
        result={'phase':phase,'ident':ident,'runtime_sha':runtime_sha,'source_removed':not src.exists(),'loader_no_cpython_or_coreclr':True,'oracle_sha':H(oracle[1]),'oracle_B':len(oracle[1]),'entry_sha':H(entrytext.encode()),'diagnostic':note}
        results[ident]=result;dump(ident,result);print('ACTUAL_LAST_GC_DIAGNOSTIC',json.dumps(result,sort_keys=True),flush=True)
    except Exception as exc:
        import traceback;traceback.print_exc();frontiers.append({'ident':ident,'stage':stage,'error':str(exc)});print('ACTUAL_GC_DIAGNOSTIC_FRONTIER',ident,stage,str(exc),flush=True)
dump('summary',{'complete':sorted(results),'frontiers':frontiers,'phase':phase,'formal_RSS_ratio':None,'timing_or_speed_measured':False,'managed_live_peak_proven':False})
assert len(results)==2,frontiers
