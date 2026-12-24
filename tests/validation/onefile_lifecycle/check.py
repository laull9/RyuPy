"""Exact v16 OneFile structural startup/lifecycle audit on own CI children only.
No timing/RSS, no ptrace escalation, no product changes or deployment-trim assertions.
"""
import collections,hashlib,json,os,pathlib,platform,re,shutil,sqlite3,stat,subprocess as sp,sys
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from benchlib.artifact import application_layout
from project_cost import product
import fetch_projects
BASE='d581c7ca9a462d395468c0f80effa7d8572b6319';TREE='b7059e6ebbcd73fd5639970efbca91ba6120a08a'
assert sys.platform=='linux' and platform.machine()=='x86_64'
top=P(os.environ['WORKROOT'])/'life';top.mkdir();receipts=top.parent/'receipts';receipts.mkdir();cli=root/'target/release/ryupy'
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH','LD_DEBUG','LD_LIBRARY_PATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
def invoke(cmd,cwd,e=env,limit=300):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    r=invoke(cmd,cwd,e,limit);assert r.returncode==0,(cmd,r.stderr[-1500:]);return r.stdout
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'error':r.stderr.decode('utf-8','backslashreplace')[-1500:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
assert good(['git','rev-parse','HEAD'],root).strip().decode()==BASE and good(['git','rev-parse','HEAD^{tree}'],root).strip().decode()==TREE
assert not good(['git','status','--porcelain','--untracked-files=no'],root).strip()
assert good(['dotnet','--version'],root).strip()==b'10.0.403'
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for ver,p in cpbins.items():assert good([p,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+ver
_,rows=load_inputs(root)
lock={}
for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        name,ver,file,digest,url=line.split('\t');lock[name,ver]=(file,digest,url)
def locked_sdist(row,src):
    locked=src/'locked';(locked/'_dist').mkdir(parents=True);name,ver=row['pypi'],row['version']
    filename,digest,url=lock[name,ver];assert row['deps']=='-' and filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
    archive=locked/'_dist'/filename;assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/f'{name}-{ver}');audit_sources(root,locked,[row])
    return source_dirs([row],locked),digest
def clean(home,tmp):
    home.mkdir(exist_ok=True);tmp.mkdir(exist_ok=True)
    return {'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONDONTWRITEBYTECODE':'1'}
def dbcheck(cwd):
    path=cwd/'portable.sqlite3'
    assert path.is_file()
    with sqlite3.connect(path) as db:assert db.execute('select * from records order by id').fetchall()==[(1,'原目录',b'\x00\xff'),(2,'待搬迁',b'abc')]
def elf_needed(p):
    return [re.search(r'\[(.*?)\]',line).group(1) for line in good(['readelf','-dW',p],top).decode('utf-8','replace').splitlines() if '(NEEDED)' in line and re.search(r'\[(.*?)\]',line)]
payload_index,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[line for line in payload_index.read_text(encoding='utf-8').splitlines() if line.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
runtime_path=json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
runtime=P(runtime_path)
assert runtime.resolve()==(payload_index.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
runtime_sha=sha(runtime)
# Ordinary own-child qualification; no elevated tracing, sysctl, alternative tracer on denial.
tracer=shutil.which('strace');trace_ready=False
trace_args=['-ff','-qq','-ttt','-yy','-s','1','-e','trace=%file,%process,read,pread64,readv,preadv,preadv2,write,pwrite64,writev,pwritev,pwritev2,mmap,munmap,close']
if tracer:
    pre=invoke([tracer,'-ff','-qq','-yy','-s','1','-e','trace=execve','-o',top/'preflight','--','/usr/bin/true'],top,env,30)
    trace_ready=pre.returncode==0 and any('execve("/usr/bin/true"' in p.read_text(errors='replace') for p in top.glob('preflight.*'))
    print('OWN_CHILD_STRACE_PREFLIGHT',trace_ready,receipt(pre),flush=True)
else:print('OWN_CHILD_STRACE_PREFLIGHT unavailable',flush=True)
def loader(audit,at_least=1):
    ld=list(audit.glob('ld.*'));assert len(ld)>=at_least and all(p.stat().st_size>0 for p in ld)
    no_provider=not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
    assert no_provider,(audit,'CPython/CoreCLR loader present')
    return {'loader_process_files':len(ld),'no_cpython_or_coreclr':no_provider}
def records(audit):
    output=[];edges=collections.defaultdict(set)
    for p in sorted(audit.glob('trace.*')):
        pid=int(p.name.rsplit('.',1)[1]);pending=None
        for raw in p.read_text(encoding='utf-8',errors='replace').splitlines():
            m=re.match(r'^(\d+\.\d+)\s+(.*)$',raw)
            if not m:continue
            t,call=m.groups()
            if call.endswith('<unfinished ...>'):
                pending=(t,call.removesuffix('<unfinished ...>'));continue
            resume=re.match(r'^<\.\.\. \w+ resumed>(.*)$',call)
            if resume:
                if pending is None:continue
                t,begin=pending;call=begin+resume.group(1);pending=None
            output.append((t,pid,call))
            child=re.match(r'^(?:clone3?|fork|vfork)\(.*\)\s+=\s+([1-9]\d*)$',call)
            if child:edges[pid].add(int(child.group(1)))
    return output,edges
def child_set(seed,edges):
    out={seed};todo=[seed]
    while todo:
        p=todo.pop()
        for child in edges.get(p,()):
            if child not in out:out.add(child);todo.append(child)
    return out
def path_fd(call):
    m=re.match(r'^(write|pwrite64|writev|pwritev|pwritev2|read|pread64|readv|preadv|preadv2)\(\d+<([^>]+)>.*\)\s+=\s+(\d+)(?:\s.*)?$',call)
    return m.groups() if m else None
def parse_extract(audit,tmp,stem,expected):
    all_rows,edges=records(audit);prefix=str(tmp.resolve())+'/ryupy-onefile-'
    execs=[]
    for t,pid,call in all_rows:
        m=re.match(r'^execve\("([^"]+)".*\)\s+=\s+0$',call)
        if m and m.group(1).startswith(prefix):
            path=P(m.group(1));assert path.name==stem and path.parent.parent==tmp.resolve()
            execs.append((t,pid,path))
    assert len(execs)==1,(audit,execs)
    _,inner_pid,executable=execs[0];private=executable.parent;private_prefix=str(private)+'/'
    relevant=[];writes=collections.Counter();reads=collections.Counter();opens=set();maps=set();creates=set();mkdir=[];rmdir=[];inner_pids=child_set(inner_pid,edges)
    for t,pid,call in all_rows:
        if str(private) not in call:continue
        relevant.append((t,pid,call))
        m=path_fd(call)
        if m:
            op,fdpath,n=m
            if fdpath.startswith(private_prefix):
                name=fdpath[len(private_prefix):];value=int(n)
                if op.startswith(('write','pwrite')):writes[name]+=value
                elif pid in inner_pids:reads[name]+=value
        result=re.search(r'\s+=\s+\d+<([^>]+)>',call)
        if call.startswith(('openat(','open(','openat2(','creat(')) and result:
            fdpath=result.group(1)
            if fdpath.startswith(private_prefix):
                name=fdpath[len(private_prefix):]
                if 'O_CREAT' in call and 'O_EXCL' in call:creates.add(name)
                if pid in inner_pids:opens.add(name)
        if pid in inner_pids and call.startswith('mmap('):
            for path in re.findall(r'<([^>]+)>',call):
                if path.startswith(private_prefix):maps.add(path[len(private_prefix):])
        if (call.startswith('mkdir(') or call.startswith('mkdirat(')) and f'"{private}"' in call and re.search(r',\s*0700\)\s+=\s+0',call):mkdir.append(t)
        if (call.startswith('rmdir(') or ('AT_REMOVEDIR' in call and call.startswith('unlinkat('))) and f'"{private}"' in call and re.search(r'\)\s+=\s+0$',call):rmdir.append(t)
    # Save only own extracted temp paths; never inspect or upload other host/user files.
    (receipts/(audit.name+'-owned-paths.log')).write_text('\n'.join(f'{t} {pid} {call}' for t,pid,call in relevant)+'\n')
    assert len(mkdir)==1,(audit,'0700 private directory not observed',mkdir)
    assert creates==set(expected),(audit,'exclusive regular creates',sorted(set(expected)-creates),sorted(creates-set(expected)))
    actual_writes={name:writes[name] for name in expected}
    assert not set(writes)-set(expected) and actual_writes=={name:r['size'] for name,r in expected.items()},(audit,'write bytes',sum(writes.values()),sum(r['size'] for r in expected.values()),[(k,actual_writes[k],v['size']) for k,v in expected.items() if actual_writes[k]!=v['size']][:8])
    # Cleanup is independently verified from the actual temporary root being absent.
    assert not private.exists(),(audit,'private directory survived')
    return {'temp_root':private.name,'inner_exec':executable.name,'inner_pid':inner_pid,'actual_exclusive_create_files':len(creates),'logical_successful_write_bytes':sum(writes.values()),'per_file_writes':actual_writes,
            'inner_observed_open_paths':sorted(opens),'inner_read_return_bytes_by_path':dict(reads),'inner_mapped_paths':sorted(maps),'root_created_mode0700':True,'root_removed':True,
            'order_only_mkdir':mkdir[0],'order_only_rmdir':rmdir[0] if len(rmdir)==1 else None}
def launch(shell,args,cwd,tmp,audit,traced):
    cwd.mkdir();audit.mkdir();e=clean(cwd/'home',tmp)
    e.update(PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    cmd=[shell,*args]
    if traced:cmd=[tracer,*trace_args,'-o',audit/'trace','--',*cmd]
    p=sp.Popen(cmd,cwd=cwd,env=e,stdout=sp.PIPE,stderr=sp.PIPE)
    return p,e
def finish(p):
    try:o,e=p.communicate(timeout=300)
    except sp.TimeoutExpired:p.kill();p.communicate();raise
    return sp.CompletedProcess(p.args,p.returncode,o,e)
selected=('sortedcontainers','pyfiglet','sqlite-portable');results={}
for ident in selected:
    case=top/ident;case.mkdir();src=case/'src';src.mkdir();args=[];roots=[]
    if ident=='sqlite-portable':
        entry_src=root/'tests/aot/sqlite3/portable.py';incs=[];archive_sha=None;args=['seed']
    else:
        row,=[r for r in rows if r['id']==ident];entry_src=root/'tests/projects'/row['entry'];incs,archive_sha=locked_sdist(row,src);roots=[row['import']]
    entry=src/entry_src.name;entry.write_bytes(entry_src.read_bytes());stem=entry.stem
    refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir();e=clean(cwd/'home',cwd/'tmp')
        refs[ver]=invoke([cp,'-SB',entry,*args],cwd,dict(e,PYTHONPATH=os.pathsep.join(map(str,incs))),180)
        if ident=='sqlite-portable':dbcheck(cwd)
    assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr and r.stdout for r in refs.values())
    ref=refs['3.12.13'];print('LIFE_DUAL_CP',ident,receipt(ref),flush=True)
    out=src/'out'
    built=invoke([cli,'--native','build',entry,'--onefile','-o',out,*[x for p in incs for x in ('-I',p)]],src,env,1200)
    print('LIFE_REAL_BUILD',ident,receipt(built),flush=True);assert built.returncode==0
    dist=out/(stem+'.dist');shell=out/(stem+'.onefile')/stem;inner=dist/stem
    image_header(shell,'linux-x64');image_header(inner,'linux-x64');assert list(shell.parent.iterdir())==[shell]
    layout=application_layout(dist);manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    owned=product(dist,stem,roots);files=check_artifacts(dist,manifest['artifacts'],layout.relative_manifest,allow_omitted=True)
    roles={a['relative_path']:a['role'] for a in manifest['artifacts']};roles[layout.relative_manifest]='artifact_manifest_self'
    expected={name:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[name]} for name,p in files.items()}
    assert not any(p.name=='cpython-provider.json' or 'libpython' in p.name.lower() or p.suffix in ('.py','.pyc') for p in files.values())
    rsp,=list((out/(stem+'.build')).rglob('*.ilc.rsp'))
    assert stem.encode()+b'.dll' in rsp.read_bytes()
    refs_runtime=[]
    for line in rsp.read_text(encoding='utf-8-sig').splitlines():
        if line.strip().startswith('-r:'):
            path=P(line.strip()[3:].strip('"'))
            if path.name=='RyuPy.Runtime.dll':refs_runtime.append(path)
    actual_runtime,=refs_runtime;assert sha(actual_runtime)==runtime_sha
    moved=case/'moved';moved.mkdir();exe=moved/stem;shutil.copy2(shell,exe)
    moved_dist=case/'directory';shutil.copytree(dist,moved_dist)
    bare_dir=case/'bare';bare_dir.mkdir();bare=bare_dir/stem;shutil.copy2(inner,bare)
    evidence={'original_entry_sha':sha(entry),'archive_sha':archive_sha,'source_output':receipt(ref),'full_dist_files':expected,'full_dist_logical_bytes':sum(r['size'] for r in expected.values()),'shell_sha':sha(shell),'shell_bytes':shell.stat().st_size,'inner_sha':sha(inner),'inner_bytes':inner.stat().st_size,'actual_runtime_sha':runtime_sha,'inner_DT_NEEDED':elf_needed(inner),'shell_DT_NEEDED':elf_needed(shell),'schema':manifest['schema_version']}
    shutil.rmtree(src);assert not src.exists() and list(moved.iterdir())==[exe] and list(bare_dir.iterdir())==[bare]
    shared_tmp=case/'shared-tmp';shared_tmp.mkdir()
    run_rows=[]
    def execute(label):
        cwd=case/('run-'+label);audit=case/(ident+'-'+label);p,e=launch(exe,args,cwd,shared_tmp,audit,trace_ready);r=finish(p);assert eq(r,ref),(ident,label,receipt(r))
        if ident=='sqlite-portable':dbcheck(cwd)
        info={'run':label,'receipt':receipt(r),**loader(audit,2)}
        if trace_ready:info['extraction']=parse_extract(audit,shared_tmp,stem,expected)
        assert not list(shared_tmp.iterdir()),(ident,label,'temporary root remains')
        run_rows.append(info);print('LIFE_MOVED_ONEFILE',ident,label,'exact',True,'trace',trace_ready,'logical_writes',info.get('extraction',{}).get('logical_successful_write_bytes'),flush=True)
    execute('seq1');execute('seq2')
    if ident!='sqlite-portable':
        launches=[]
        for label in ('parallel1','parallel2'):
            cwd=case/('run-'+label);audit=case/(ident+'-'+label);p,e=launch(exe,args,cwd,shared_tmp,audit,trace_ready);launches.append((label,p,cwd,audit))
        assert all(p.poll() is None for _,p,_,_ in launches),'parallel children not simultaneously alive at launch'
        parallel=[]
        for label,p,cwd,audit in launches:
            r=finish(p);assert eq(r,ref),(ident,label,receipt(r));info={'run':label,'receipt':receipt(r),**loader(audit,2)}
            parallel.append((info,audit))
        assert not list(shared_tmp.iterdir()),'parallel temporary roots remain'
        for info,audit in parallel:
            if trace_ready:info['extraction']=parse_extract(audit,shared_tmp,stem,expected)
            run_rows.append(info);print('LIFE_MOVED_ONEFILE',ident,info['run'],'exact',True,'trace',trace_ready,'logical_writes',info.get('extraction',{}).get('logical_successful_write_bytes'),flush=True)
        if trace_ready:
            a,b=[p[0]['extraction'] for p in parallel]
            evidence['parallel_distinct_roots']=a['temp_root']!=b['temp_root']
            assert evidence['parallel_distinct_roots']
            if a['order_only_rmdir'] is not None and b['order_only_rmdir'] is not None:
                evidence['parallel_roots_overlap']=max(a['order_only_mkdir'],b['order_only_mkdir'])<min(a['order_only_rmdir'],b['order_only_rmdir'])
            else:evidence['parallel_roots_overlap']='unproved order; distinct roots observed'
    if trace_ready:
        assert len({q['extraction']['temp_root'] for q in run_rows})==len(run_rows)
    # Same built directory, no wrapper/extraction required. Full dependencies unchanged.
    cwd=case/'direct-cwd';tmp=case/'direct-tmp';audit=case/(ident+'-direct')
    p,e=launch(moved_dist/stem,args,cwd,tmp,audit,trace_ready);r=finish(p);assert eq(r,ref)
    if ident=='sqlite-portable':dbcheck(cwd)
    assert not list(tmp.iterdir())
    evidence['direct_directory']={'receipt':receipt(r),**loader(audit,1),'temporary_root_empty':True}
    if trace_ready:
        rows_trace,_=records(audit)
        assert not any(str(tmp.resolve())+'/ryupy-onefile-' in call for _,_,call in rows_trace)
        evidence['direct_directory']['extraction_private_root_syscalls_absent']=True
    # Bare scratch inner control: never a product change. No host fallback removal or fabricated success.
    if ident=='pyfiglet' and P('/usr/local/share/pyfiglet').exists():
        evidence['bare_inner']={'refused':'system fallback directory exists; not a clean negative control'}
    else:
        cwd=case/'bare-cwd';tmp=case/'bare-tmp';audit=case/(ident+'-bare')
        p,e=launch(bare,args,cwd,tmp,audit,False);r=finish(p)
        observed={'receipt':receipt(r),'same_as_dual_cp':eq(r,ref),**loader(audit,1),'temporary_root_empty':not list(tmp.iterdir())}
        if ident=='sqlite-portable' and r.returncode==0:dbcheck(cwd)
        evidence['bare_inner']=observed
        print('LIFE_BARE_INNER_CONTROL',ident,json.dumps(observed),flush=True)
    evidence['onefile_runs']=run_rows;evidence['trace_qualified']=trace_ready
    # Preserve exact path-level evidence; console shows compact structure only.
    if trace_ready:
        observation=[]
        for info in run_rows:
            x=info['extraction'];accessed=set(x['inner_observed_open_paths'])|set(x['inner_read_return_bytes_by_path'])|set(x['inner_mapped_paths'])|{stem}
            unaccessed=[name for name in expected if name not in accessed]
            observation.append({'run':info['run'],'root':x['temp_root'],'logical_write_bytes':x['logical_successful_write_bytes'],'files':x['actual_exclusive_create_files'],'inner_observed_open_paths':x['inner_observed_open_paths'],'inner_mapped_paths':x['inner_mapped_paths'],'inner_read_return_bytes_by_path':x['inner_read_return_bytes_by_path'],'not_observed_access_file_count':len(unaccessed),'not_observed_access_raw_bytes':sum(expected[n]['size'] for n in unaccessed)})
        evidence['observed_path_summary']=observation
        print('LIFE_ACTUAL_STRUCTURE',ident,json.dumps({'full_dist_bytes':evidence['full_dist_logical_bytes'],'files':len(expected),'inner_DT_NEEDED':evidence['inner_DT_NEEDED'],'runs':observation,'parallel_distinct_roots':evidence.get('parallel_distinct_roots'),'parallel_roots_overlap':evidence.get('parallel_roots_overlap'),'bare_inner':evidence['bare_inner']},ensure_ascii=False),flush=True)
    results[ident]=evidence;dump(ident,evidence)
dump('overall',{'product':BASE,'trace_qualified':trace_ready,'projects':results,'notes':'Logical successful write syscalls, not physical disk bytes or time. Observed read/open/mmap only for these exact entries, not evidence that assets are generally removable. Bare scratch control not a proposed product or changed default.'})
assert trace_ready,'own-child strace unavailable/refused; retain actual correctness, no logical IO attribution'
