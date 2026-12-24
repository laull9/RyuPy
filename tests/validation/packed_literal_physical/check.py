# 跨平台真实项目：固定 git 入口和锁定 sdist，两个独立 CP 与实际 ILC 产物逐字对比。
# 不屏蔽 SyntaxWarning，不以按行或换行归一化比较替代原始流；无包专用适配。
import hashlib,json,os,pathlib,platform,shutil,subprocess as sp,sys,base64,csv,io,re,stat,urllib.request,zipfile
from urllib.parse import urlparse
P=pathlib.Path;root=P(os.environ['STOCK_ROOT']).resolve();candidate=P(os.environ['CANDIDATE_ROOT']).resolve();sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
from manifest_verify import image_header
win=False;rid='osx-arm64' if sys.platform=='darwin' else 'linux-x64';assert (sys.platform=='darwin' and platform.machine()=='arm64') or (sys.platform=='linux' and platform.machine()=='x86_64')
top=P(os.environ['WORKROOT'])/'packed-ab';top.mkdir();cli=root/'target/release/ryupy'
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


# Actual product A/B independent full outputs, linked PE, size and cumulative allocation only.
receipts=top.parent/'receipts';receipts.mkdir(exist_ok=True);harness=P(__file__).resolve().parent
def dump(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def build_reader():
    ts=top/'AuditPE';ts.mkdir()
    (ts/'Program.cs').write_bytes((harness/'AuditPE.cs').read_bytes())
    (ts/'AuditPE.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable></PropertyGroup></Project>')
    r=invoke(['dotnet','build','-c','Release','-o','bin-out'],ts,env,300);assert r.returncode==0,(receipt(r),r.stdout.decode('utf-8','replace')[-4000:])
    return ts/'bin-out/AuditPE'
reader=build_reader()
def locked_sdists(ids,src):
    selected=[next(row for row in rows if row['id']==ident) for ident in ids]
    expected={'wcwidth':('0.2.13','72ea0c06399eb286d978fdedb6923a9eb47e1c486ce63e9b4e64fc18303972b5'),'sortedcontainers':('2.4.0','25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88'),'binaryornot':('0.4.4','359501dfc9d40632edc9fac890e19542db1a287bbcfa58175b66658392018061'),'chardet':('5.2.0','1b3b6ff479a8c414bc3fa2c0852995695c4a026dcd6d0633b2dd092ca39c1cf7')}
    locked=src/'locked';(locked/'_dist').mkdir(parents=True)
    for row in selected:
        name,ver=row['pypi'],row['version'];filename,digest,url=lock[name,ver]
        assert (ver,digest)==expected[name] and filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
        print('ACTUAL_LOCKED_SOURCE',name,ver,digest,flush=True)
        archive=locked/'_dist'/filename;assert fetch_projects.download(url,archive)==digest
        fetch_projects.extract(archive,locked/f'{name}-{ver}')
    audit_sources(root,locked,selected)
    return source_dirs(selected,locked)

def binary_corpus(cwd):
    from collections import Counter
    file='matplotlib-3.9.4-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl';whash='173ac3748acaac21afcc3fa1633924609ba1b87749006bc25051c52c422a5d00'
    with urllib.request.urlopen('https://pypi.org/pypi/matplotlib/3.9.4/json',timeout=35) as f:meta=json.load(f)
    asset,=[r for r in meta['urls'] if r['filename']==file]; assert asset['digests']['sha256']==whash and 8_000_000<asset['size']<9_000_000 and urlparse(asset['url']).hostname=='files.pythonhosted.org'
    with urllib.request.urlopen(asset['url'],timeout=55) as f:raw=f.read(asset['size']+1)
    assert len(raw)==asset['size'] and H(raw)==whash
    items=[];ext=Counter();n=0
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        infos=sorted((x for x in zf.infolist() if not x.is_dir()),key=lambda q:q.filename)
        assert 300<len(infos)<3000 and len({x.filename for x in infos})==len(infos) and sum(x.file_size for x in infos)<100_000_000
        for i,it in enumerate(infos):
            name=it.filename;pp=pathlib.PurePosixPath(name);assert not pp.is_absolute() and '..' not in pp.parts and not any(c in name for c in ('\t','\n','\\','\0'))
            # 保留名称和扩展名语义，但打散包结构，关闭语料的模块导入可能；不安装、不执行 wheel。
            dest=cwd/'files'/str(i)/pp.name;dest.parent.mkdir(parents=True);d=zf.read(it);assert len(d)==it.file_size
            dest.write_bytes(d);ext[pp.suffix.lower()]+=1;n+=len(d);items.append((name,dest.relative_to(cwd).as_posix()))
    assert ext['.so']>=2 and ext['.ttf']>=2 and ext['.png']>=2 and ext['.py']>=100,ext
    manifest=''.join(name+'\t'+loc+'\n' for name,loc in items).encode();(cwd/'files.tsv').write_bytes(manifest)
    print('CORPUS_WHEEL',file,whash,'all-members',len(items),'logical',n,'manifest',H(manifest),dict(ext.most_common(12)),flush=True)
    assert len(items)==588 and n==20_952_015 and H(manifest)=='286d19ad00b4a632c43a2490dfad3ba5385e440a84ca2d8b121b25eca96719db'
    return items
BASE='72aa23da344f6bd08b9663d7e0ab9a41af8a050b'
TREE='63eae2d82557fdced51babdcb36d82a52eae8639'
assert os.environ['PRODUCT']==BASE
PRODUCT=os.environ['CANDIDATE_COMMIT'];PRODUCT_TREE=os.environ['CANDIDATE_TREE']
def git(repo,*args):
    x=invoke(['git',*args],repo,env,30);assert x.returncode==0;return x.stdout.strip().decode()
assert git(root,'rev-parse','HEAD')==BASE and git(root,'rev-parse','HEAD^{tree}')==TREE
assert git(candidate,'rev-parse','HEAD')==PRODUCT and git(candidate,'rev-parse','HEAD^{tree}')==PRODUCT_TREE
assert git(root,'status','--porcelain','--untracked-files=no')==git(candidate,'status','--porcelain','--untracked-files=no')==''
assert (root/'tests/projects/lock.tsv').read_bytes()==(candidate/'tests/projects/lock.tsv').read_bytes()
assert (root/'tests/projects/manifest.tsv').read_bytes()==(candidate/'tests/projects/manifest.tsv').read_bytes()
def runtime_identity(repo):
    payload,=list((repo/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
    decl,=[x for x in payload.read_text(encoding='utf-8').splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
    p=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
    assert p.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
    return p,H(p.read_bytes())
old_runtime,old_sha=runtime_identity(root);new_runtime,new_sha=runtime_identity(candidate)
now={'stock':{'include_path':str(old_runtime),'sha':old_sha,'source':BASE,'tree':TREE},'candidate':{'include_path':str(new_runtime),'sha':new_sha,'source':PRODUCT,'tree':PRODUCT_TREE,'helper_source_sha':H((candidate/'runtime/RyuPy.Runtime/PyPackedLiteralTuple.cs').read_bytes())}}
print('PACKED_RUNTIME_IDENTITIES_BEFORE_ASSERT',json.dumps(now,sort_keys=True),flush=True)
dump(receipts/'actual-runtime-input-identities.json',now)
shutil.copy2(new_runtime,receipts/'candidate-actual-RyuPy.Runtime.dll')
frozen=json.loads((receipts/'stock-identity-summary.json').read_bytes())['stock']
assert frozen['actual_include_path']==str(old_runtime) and frozen['actual_sha']==old_sha==H((receipts/'stock-RyuPy.Runtime.dll').read_bytes())
assert old_sha=='d2f9ad9938c6860e2b6fbf7b5f1cd068bf52e850d2b243bb682d92ffa003f6c7' and new_sha!=old_sha
def audit_pe(path,dest):
    r=invoke([reader,path,dest],top,env,300)
    assert r.returncode==0 and not r.stdout and not r.stderr,receipt(r)
    j=json.loads(dest.read_bytes());assert j['assembly_sha256']==H(path.read_bytes())
    return j
runtime_old=audit_pe(old_runtime,receipts/'stock-runtime-pe.json')
runtime_new=audit_pe(new_runtime,receipts/'candidate-runtime-pe.json')
assert runtime_old['runtime_method_signatures']==[] and runtime_new['runtime_method_signatures']==['00021C1D1C0E'],runtime_new['runtime_method_signatures']
print('ACTUAL_RUNTIME_IDENTITIES',old_sha,new_sha,runtime_new['runtime_method_signatures'],flush=True)
def build_arm(case,ident,arm,source,incs,cwd):
    repo=root if arm=='stock' else candidate
    cli=repo/'target/release/ryupy';assert cli.is_file()
    dst=case/('src-'+{'stock':'aa','default':'bb','packed':'cc'}[arm])
    shutil.copytree(source,dst)
    copied=[dst/P(p).relative_to(source) for p in incs]
    entry=dst/'entry.py';out=dst/'aot'
    args=[cli,'--native']
    if arm=='packed':args+=['--experimental-packed-literal-trees']
    args+=['build',entry,'--aot','-o',out,*[v for inc in copied for v in ('-I',inc)]]
    r=invoke(args,dst,env,1200);print('PACKED_ACTUAL_BUILD',ident,arm,receipt(r),flush=True);assert r.returncode==0
    audit=receipts/ident/arm;audit.mkdir(parents=True)
    (audit/'build.stderr').write_bytes(r.stderr);(audit/'build.stdout').write_bytes(r.stdout)
    actual_path,=[x.removeprefix('CIL 中间产物：') for x in r.stderr.decode().splitlines() if x.startswith('CIL 中间产物：')]
    managed=P(actual_path);assert managed.is_file() and managed.is_relative_to(out)
    rsp,=out.rglob('*.ilc.rsp');shutil.copy2(rsp,audit/'actual-input.ilc.rsp')
    runtime_paths=[];main_paths=[]
    for line in rsp.read_text(encoding='utf-8-sig').splitlines():
        raw=line.strip();p=P((raw[3:] if raw.startswith('-r:') else raw).strip('"'))
        if raw.startswith('-r:') and p.name=='RyuPy.Runtime.dll':runtime_paths.append(p)
        if p.name=='entry.dll' and p.is_file():main_paths.append(p)
    runtime,=runtime_paths
    assert H(runtime.read_bytes())==(old_sha if arm=='stock' else new_sha)
    assert main_paths and all(p.read_bytes()==managed.read_bytes() for p in main_paths)
    observed=audit/'actual-entry.dll';shutil.copy2(managed,observed)
    info=audit_pe(observed,audit/'actual-pe.json')
    plans=list(out.rglob('packed-literal-plan.txt'))
    if arm=='packed':
        plan,=plans;shutil.copy2(plan,audit/'actual-packed-plan.txt')
    else:assert not plans
    dist=out/'entry.dist';exe=dist/'entry';image_header(exe,'linux-x64')
    assert not any(p.name=='cpython-provider.json' or p.name.lower().startswith(('libpython','ryupy.cpython')) or p.suffix in ('.py','.pyc','.pyd') for p in dist.rglob('*'))
    mf,=dist.rglob('ryupy-artifact.json');manifest=json.loads(mf.read_bytes());assert manifest['toolchain']['sdk_version']=='10.0.403'
    request=manifest['compiler']['options'].get('experimental_packed_literal_trees')
    assert (request is not None)==(arm=='packed')
    if arm=='packed':assert request['requested'] is True
    moved=case/('moved-'+arm);shutil.copytree(dist,moved);target=moved/'entry';assert H(target.read_bytes())==H(exe.read_bytes())
    inventory={str(p.relative_to(moved)):{'bytes':p.stat().st_size,'sha':H(p.read_bytes())} for p in sorted(moved.rglob('*')) if p.is_file()}
    dump(audit/'dist-inventory.json',inventory)
    shutil.rmtree(dst);assert not dst.exists()
    return {'target':target,'audit':audit,'info':info,'inventory':inventory,'exe_B':target.stat().st_size,'managed_B':observed.stat().st_size,
            'dist_B':sum(v['bytes'] for v in inventory.values()),'runtime_sha':H(runtime.read_bytes()) if runtime.exists() else (old_sha if arm=='stock' else new_sha),'manifest':manifest}
def run_arm(case,id,arm,m,cwd,oracle,neutral):
    e=worker_env(neutral,False);e.update(PYTHONHOME='/absent',DOTNET_ROOT='/absent')
    target=m['target'];audit=m['audit'];vals=[]
    for i in range(3):
        st=audit/f'actual-stats-{i}.json';r=invoke([target],cwd,dict(e,RYUPY_STATS=str(st)),900)
        (audit/f'actual-{i}.out').write_bytes(r.stdout);(audit/f'actual-{i}.err').write_bytes(r.stderr)
        assert (r.returncode,r.stdout,r.stderr)==oracle and st.is_file(),receipt(r)
        d=json.loads(st.read_bytes());v=d['alloc_bytes'];assert type(v) in (int,float) and int(v)==v and 0<v<2**53 and d['jit_methods']==0
        vals.append(int(v))
    r=invoke([target],cwd,dict(e,LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/('ld-'+arm))),900)
    assert (r.returncode,r.stdout,r.stderr)==oracle
    logs=list(case.glob('ld-'+arm+'.*'));assert logs and all(p.stat().st_size for p in logs)
    assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in logs)
    for i,p in enumerate(logs):shutil.copy2(p,audit/f'actual-loader-{i}.txt')
    m['alloc']=vals
    print('PACKED_ACTUAL_MOVED',id,arm,dict(oracle_sha=H(oracle[1]),oracle_B=len(oracle[1]),managed_B=m['managed_B'],exe_B=m['exe_B'],dist_B=m['dist_B'],alloc=vals),flush=True)

from collections import Counter, defaultdict
from statistics import median
def int_operand(ins):
    op=ins['op']
    if op=='ldc.i4.m1':return -1
    if re.fullmatch(r'ldc\.i4\.[0-8]',op):return int(op[-1])
    if op in ('ldc.i4.s','ldc.i4','ldc.i8'):return int.from_bytes(bytes.fromhex(ins['operand']),'little',signed=True)
    raise AssertionError(ins)
def init_map(info):
    ins=info['initializer'];entries={}
    for j,x in enumerate(ins):
        if x['op']!='call' or x['target']!='RyuPy.Runtime.PyOps::BoxInt':continue
        n=int_operand(ins[j-1]);assert n not in entries
        packed=(j>=3 and ins[j-3]['op']=='ldsfld' and ins[j-3]['target']=='Field:__packed_literal_pool_v1')
        index=int_operand(ins[j-2]) if packed else None
        after=ins[j+1];field=None
        if packed and after['op']=='dup':
            store=ins[j+2];assert store['op']=='stsfld' and store['target'].startswith('Field:__lit_')
            field=store['target'][6:];assert ins[j+3]['op'].startswith('stelem')
        elif packed:
            assert after['op'].startswith('stelem'),after
        else:
            assert after['op']=='stsfld' and after['target'].startswith('Field:__lit_')
            field=after['target'][6:]
        entries[n]={'field':field,'pool_index':index}
    return entries
def parse_plan(p):
    lines=p.read_text().splitlines();m=re.fullmatch(r'schema=1 status=applied roots=(\d+) pool=(\d+) packed_only=(\d+) shared=(\d+)',lines[0]);assert m,lines[:3]
    summary=dict(zip(('roots','pool','packed_only','shared'),map(int,m.groups())))
    keys={};roots=[]
    for line in lines[1:]:
        if line.startswith('KEY '):
            _,idx,value,kind=line.split();idx=int(idx);assert idx not in keys and kind in ('packed-only','shared');keys[idx]=(int(value),kind)
        elif line.startswith('ROOT '):
            m=re.fullmatch(r'ROOT module=(\d+) function=(\d+) block=(\d+) site=(\d+) codegen=(\S+) leaves=(\d+) tuples=(\d+) depth=(\d+) data=(\[.*\])',line);assert m,line[:100]
            roots.append({'module':int(m[1]),'function':int(m[2]),'block':int(m[3]),'site':int(m[4]),'codegen':m[5],'leaves':int(m[6]),'tuples':int(m[7]),'depth':int(m[8]),'units':json.loads(m[9])})
    assert sorted(keys)==list(range(summary['pool'])) and len(roots)==summary['roots']
    assert len(set(v for v,_ in keys.values()))==len(keys)
    assert sum(k=='packed-only' for _,k in keys.values())==summary['packed_only']
    assert len(keys)-summary['packed_only']==summary['shared']
    return summary,keys,roots
def unpack_tokens(root,keys):
    a=root['units'];assert a[:5]==[0x504c,1,root['leaves'],root['tuples'],root['depth']]
    cursor=5;counts=Counter();nodes=0;deepest=0
    def visit(depth):
        nonlocal cursor,nodes,deepest
        assert a[cursor]==0;nodes+=1;deepest=max(depth,deepest);arity=a[cursor+1];cursor+=2
        assert 1<=arity<=8192 and depth<=8
        for _ in range(arity):
            if a[cursor]==0:visit(depth+1)
            else:
                k=a[cursor]-1;cursor+=1;assert k in keys
                counts[keys[k][0]]+=1
    visit(1);assert cursor==len(a) and sum(counts.values())==root['leaves'] and nodes==root['tuples'] and deepest==root['depth']
    return counts
def physical_fields(m,id,expected):
    stock=m['stock']['info'];ordinary=m['default']['info'];packed=m['packed']['info']
    for info in (stock,ordinary):
        assert not info['packed_calls'] and not info['packed_member_signatures'] and '__packed_literal_pool_v1' not in info['fields']
    assert stock['fields']==ordinary['fields'] and stock['references']==ordinary['references']
    assert (stock['box_i64_sites'],stock['box_int_helper_sites'],stock['new_object_array_sites'],stock['instructions'])==(ordinary['box_i64_sites'],ordinary['box_int_helper_sites'],ordinary['new_object_array_sites'],ordinary['instructions'])
    old=init_map(stock);default=init_map(ordinary);new=init_map(packed)
    assert old==default and old.keys()==new.keys(),(len(old),len(default),len(new))
    summary,keys,roots=parse_plan(m['packed']['audit']/'actual-packed-plan.txt')
    assert summary==expected,(id,summary,expected)
    assert packed['packed_member_signatures']==['00021C1D1C0E']
    pool=packed['fields']['__packed_literal_pool_v1'];assert pool['private_static'] and pool['owner']=='RyuPy.Generated.Module'
    assert int_operand(packed['initializer'][0])==len(keys) and packed['initializer'][1]['op']=='newarr' and packed['initializer'][1]['target']=='System.Object' and packed['initializer'][2]['target']=='Field:__packed_literal_pool_v1'
    by_value={v:(idx,kind) for idx,(v,kind) in keys.items()}
    removed=set()
    for v,o in old.items():
        assert o['pool_index'] is None and o['field'] is not None
        if v not in by_value:assert new[v]==o
        else:
            index,kind=by_value[v];field=None if kind=='packed-only' else o['field']
            assert new[v]=={'field':field,'pool_index':index},(v,old[v],new[v],by_value[v])
            if field is None:removed.add(o['field'])
    assert len(removed)==summary['packed_only']
    assert set(packed['fields'])==(set(stock['fields'])-removed)|{'__packed_literal_pool_v1'}
    assert all(packed['fields'][f]==stock['fields'][f] for f in set(stock['fields'])-removed)
    assert packed['box_int_helper_sites']==stock['box_int_helper_sites']
    assert packed['box_i64_sites']==stock['box_i64_sites']
    assert packed['new_object_array_sites']==stock['new_object_array_sites']-sum(r['tuples'] for r in roots)+1
    expected_calls=defaultdict(list);expected_old_reads=defaultdict(Counter)
    for r in roots:
        expected_calls[r['codegen']].append(r['units'])
        for value,n in unpack_tokens(r,keys).items():expected_old_reads[value][r['codegen']+'|ldsfld']+=n
    actual_calls=defaultdict(list)
    for r in packed['packed_calls']:actual_calls[r['method']].append(r['units'])
    assert dict(expected_calls)==dict(actual_calls)
    for value,o in old.items():
        field=o['field'];refs=Counter(stock['references'].get(field,{}))
        old_reads=Counter({k:v for k,v in refs.items() if k.endswith('|ldsfld')})
        for k,n in expected_old_reads[value].items():
            assert old_reads[k]>=n
            old_reads[k]-=n
        old_reads=Counter({k:v for k,v in old_reads.items() if v})
        if field in removed:
            assert not old_reads and field not in packed['references'],(value,old_reads)
        else:
            observed=Counter({k:v for k,v in packed['references'].get(field,{}).items() if k.endswith('|ldsfld')})
            assert old_reads==observed,(value,old_reads,observed)
    # No private-pool field token escapes to another generated operation or public accessor.
    pool_refs=packed['references']['__packed_literal_pool_v1']
    assert pool_refs.get('__init_literals|stsfld')==1
    assert pool_refs.get('__init_literals|ldsfld')==len(keys)
    for method,rows in expected_calls.items():assert pool_refs.get(method+'|ldsfld')==len(rows)
    assert sum(pool_refs.values())==1+len(keys)+len(roots)
    return {'actual_roots':len(roots),'removed_fields':len(removed),'shared_keys':summary['shared'],
       'actual_stock_box_int_calls':stock['box_int_helper_sites'],'actual_packed_box_int_calls':packed['box_int_helper_sites'],
       'actual_stock_newarr_sites':stock['new_object_array_sites'],'actual_packed_newarr_sites':packed['new_object_array_sites'],
       'actual_exact_blob_matches':len(packed['packed_calls']),'actual_field_ref_ownership_verified':True}
def size_alloc_gate(m,id):
    a=m['stock'];b=m['packed'];d=m['default']
    same_files=set(a['inventory'])
    assert all(set(v['inventory'])==same_files for v in m.values())
    for path in same_files:
        if path=='entry' or path.endswith('.dbg') or path.endswith('ryupy-artifact.json'):continue
        assert a['inventory'][path]==b['inventory'][path]==d['inventory'][path],(id,path)
    accepted={}
    for field,pct,minB in [('managed_B',20,131072),('exe_B',2,131072),('dist_B',1,131072)]:
        decrease=a[field]-b[field]
        accepted[field]=(decrease>=minB and decrease*100>=a[field]*pct)
        matched=d[field]-b[field]
        accepted['matched_default_'+field]=(matched>=minB and matched*100>=d[field]*pct)
    cap=min(131072,max(16384,int(median(a['alloc'])*.02)))
    accepted['packed_alloc']=median(b['alloc'])-median(a['alloc'])<=cap and max(b['alloc'])<=max(a['alloc'])+cap
    accepted['default_alloc']=median(d['alloc'])-median(a['alloc'])<=cap and max(d['alloc'])<=max(a['alloc'])+cap
    matched_cap=min(131072,max(16384,int(median(d['alloc'])*.02)))
    accepted['matched_default_packed_alloc']=median(b['alloc'])-median(d['alloc'])<=matched_cap and max(b['alloc'])<=max(d['alloc'])+matched_cap
    report={'thresholds':accepted,'alloc_cap_B':cap,'matched_default_alloc_cap_B':matched_cap,'arms':{arm:{k:m[arm][k] for k in ('managed_B','exe_B','dist_B','alloc')} for arm in m}}
    print('PACKED_MATERIALITY',id,json.dumps(report,sort_keys=True),flush=True)
    return report
# Same original complete natural inputs, no workload substitution on rejection.
expected={
 'binaryornot':{'roots':23,'pool':6832,'packed_only':4478,'shared':2354},
 'wcwidth':{'roots':39,'pool':1110,'packed_only':1109,'shared':1},
}
results={};frontiers=[]
for id in ('binaryornot','wcwidth'):
    stage='prepare'
    try:
        case=top/id;case.mkdir();source=case/'source';source.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir()
        if id=='binaryornot':
            incs=locked_sdists(['binaryornot','chardet'],source);items=binary_corpus(cwd)
            text="from binaryornot.check import is_binary\n\nwith open(\"files.tsv\", \"r\", encoding=\"utf-8\") as stream:\n    for row in stream.read().splitlines():\n        columns = row.split(\"\\t\")\n        print(columns[0], is_binary(columns[1]))\n"
        else:
            incs=locked_sdists(['wcwidth'],source)
            row,=[r for r in rows if r['id']=='wcwidth'];p=root/'tests/projects'/row['entry'];assert git(root,'hash-object',p)=='dc573c1c482e6e726caa03f7ee320fc507741530';text=p.read_text(encoding='utf-8')
        entry=source/'entry.py';entry.write_bytes(text.encode())
        stage='dual CP'
        e=worker_env(neutral,False)
        refs={ver:invoke([cp,'-SB',entry],cwd,dict(e,PYTHONPATH=os.pathsep.join(map(str,incs))),900) for ver,cp in cpbins.items()}
        assert eq(*refs.values()) and all(r.returncode==0 and r.stdout and not r.stderr for r in refs.values())
        oracle=(0,refs['3.12.13'].stdout,b'')
        if id=='binaryornot':
            assert len(oracle[1])==25249 and H(oracle[1])=='7f408386a36b8c8924595c977ae2fdc777c63b6e7d87bc59f7a4160a1b3a766d'
            labels=Counter();lines=oracle[1].decode().splitlines();assert len(lines)==len(items)==588
            for (name,_),line in zip(items,lines):
                assert line.startswith(name+' ');labels[line[len(name)+1:]]+=1
            assert labels=={'True':88,'False':500}
        else:assert oracle[1]==b'3 4 2\n1\n'
        print('PACKED_DUAL_CP',id,{v:receipt(r) for v,r in refs.items()},flush=True)
        stage='real three-arm product compile; actual PE/ILC'
        m={}
        for arm in ('stock','default','packed'):
            m[arm]=build_arm(case,id,arm,source,incs,cwd)
            for ver,r in refs.items():(m[arm]['audit']/('CP-'+ver+'.out')).write_bytes(r.stdout)
        shutil.rmtree(source);assert not source.exists() and not any(case.glob('src-*'))
        stage='physical source-free three-arm allocation/loader/complete output'
        for arm,v in m.items():run_arm(case,id,arm,v,cwd,oracle,neutral)
        stage='whole actual PE canonical identity/field ref/tree assertion'
        field=physical_fields(m,id,expected[id])
        print('PACKED_ACTUAL_FIELD_PROOF',id,json.dumps(field,sort_keys=True),flush=True)
        material=size_alloc_gate(m,id)
        report={'field':field,'materiality':material,'dual_cp_oracle_sha':H(oracle[1]),'source_removed':True,'actual_loader_no_cpython_or_coreclr':True,'runtime_stock':old_sha,'runtime_candidate':new_sha,'no_timing_or_rss':True}
        dump(receipts/(id+'-result.json'),report);results[id]=report
    except Exception as exc:
        import traceback;traceback.print_exc();frontiers.append({'id':id,'stage':stage,'error':str(exc)});print('PACKED_ACTUAL_FRONTIER',id,stage,str(exc),flush=True)

# Generic source controls, separate from materiality. Identity lines are deliberately
# baseline-only because CP's code-object literal pooling across modules may differ.
def values(start,n):return ','.join(map(str,range(start,start+n)))
tree='(('+values(1000,32)+'),('+values(1032,32)+'))'
controls={
'identity-shared-dynamic-protected-retry':{
 'positive.py':'TABLE='+tree+'\nOTHER='+tree+'\n',
 'bridge.py':'import positive\nVALUE=1000\nALIAS=positive.TABLE[0][0]\n',
 'dynamic.py':'events=[]\ndef touch():\n    events.append("once")\n    return 77\nTABLE=('+values(2000,64)+',touch())\n',
 'shared.py':'INNER=(3000,3001)\nTABLE=('+','.join(['INNER']*64)+')\n',
 'protected.py':'try:\n    TABLE=('+values(4000,64)+')\n    raise ValueError("expected")\nexcept ValueError:\n    FLAG="caught"\n',
 'state.py':'attempts=0\nfirst=None\n',
 'retry.py':'import state\nTABLE='+tree+'\nstate.attempts+=1\nif state.attempts==1:\n    state.first=TABLE\n    raise ValueError("first")\n',
 'entry.py':'''import positive
import bridge
import dynamic
import shared
import protected
import state
old=positive.TABLE
print("table", len(old), len(old[0]), old[0][0], type(old).__name__)
print("equal-hash", old == positive.OTHER, hash(old) == hash(positive.OTHER))
print("explicit-alias", bridge.ALIAS is old[0][0], shared.TABLE[0] is shared.TABLE[-1])
print("ID_LITERAL_CROSS_MODULE", bridge.VALUE is old[0][0])
print("ID_IDENTICAL_TUPLE_CONSTANTS", old is positive.OTHER)
print("dynamic", dynamic.events, dynamic.TABLE[-1], len(protected.TABLE), protected.FLAG)
positive.TABLE=(1,2)
print("rebound", old[0][0], positive.TABLE, old is positive.TABLE)
try:
    import retry
except ValueError as ex:
    print("error", str(ex))
import retry
print("retry", state.attempts, state.first == retry.TABLE)
print("ID_RETRY_TUPLE", state.first is retry.TABLE)
print("ID_RETRY_SCALAR", state.first[0][0] is retry.TABLE[0][0])
'''},
'reflection-refused':{'entry.py':'import inspect\nTABLE=('+values(1000,64)+')\nprint(len(TABLE), TABLE[0])\n'},
'budget-refused':{'entry.py':'TABLE=('+','.join(['1000']*8193)+')\nprint(len(TABLE), TABLE[0])\n'}
}
def identities(out):
    lines=out.splitlines(keepends=True)
    pairs={}
    for line in lines:
        if line.startswith(b'ID_'):
            k=line.split(b' ',1)[0].decode();assert k not in pairs;pairs[k]=line.decode().strip()
    return b''.join(line for line in lines if not line.startswith(b'ID_')),pairs
control_results={};control_frontiers=[]
for id,files in controls.items():
    stage='control source'
    try:
        case=top/('control-'+id);case.mkdir();source=case/'source';source.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir()
        for path,text in files.items():(source/path).write_text(text,encoding='utf-8')
        e=worker_env(neutral,False)
        refs={ver:invoke([cp,'-SB',source/'entry.py'],cwd,dict(e,PYTHONPATH=str(source)),900) for ver,cp in cpbins.items()}
        assert all(r.returncode==0 and r.stdout and not r.stderr for r in refs.values()),{v:receipt(r) for v,r in refs.items()}
        cpnon,cpids=identities(refs['3.12.13'].stdout)
        assert identities(refs['3.9.25'].stdout)[0]==cpnon
        stage='control actual native compile'
        m={arm:build_arm(case,'control-'+id,arm,source,[],cwd) for arm in ('stock','default','packed')}
        shutil.rmtree(source);assert not source.exists() and not any(case.glob('src-*'))
        stage='control actual source-free runtime oracle'
        actual={}
        for arm,v in m.items():
            native_env=dict(e,PYTHONHOME='/absent',DOTNET_ROOT='/absent')
            r=invoke([v['target']],cwd,native_env,900)
            assert r.returncode==0 and r.stdout and not r.stderr,receipt(r)
            (v['audit']/'control-moved.out').write_bytes(r.stdout)
            (v['audit']/'control-moved.err').write_bytes(r.stderr)
            for ver,cp in refs.items():(v['audit']/('CP-'+ver+'.out')).write_bytes(cp.stdout)
            observed,ids=identities(r.stdout)
            assert observed==cpnon,(arm,observed,cpnon)
            if 'stock' in actual:assert r.stdout==actual['stock']
            actual[arm]=r.stdout
            l=invoke([v['target']],cwd,dict(native_env,LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/('ld-'+arm))),900)
            assert (l.returncode,l.stdout,l.stderr)==(0,r.stdout,b'')
            ld=list(case.glob('ld-'+arm+'.*'));assert ld and not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
        stage='control field, scope, and identity'
        if id=='identity-shared-dynamic-protected-retry':
            # Two positive module-init roots plus retry module root, all same64 literals;
            # bridge's ordinary 1000 remains Shared. Distinct negative fixture ranges do not consume these keys.
            plan_data=parse_plan(m['packed']['audit']/'actual-packed-plan.txt')
            assert plan_data[0]=={'roots':3,'pool':64,'packed_only':63,'shared':1},plan_data[0]
            names={x['id']:x['name'] for x in m['packed']['manifest']['modules']}
            owners=Counter(names[r['module']] for r in plan_data[2]);assert owners=={'positive':2,'retry':1},owners
            field=physical_fields(m,'generic-identity',{'roots':3,'pool':64,'packed_only':63,'shared':1})
            assert identities(actual['stock'])[1].get('ID_LITERAL_CROSS_MODULE')=='ID_LITERAL_CROSS_MODULE True'
            assert identities(actual['packed'])[1]==identities(actual['stock'])[1]
            note={'field':field,'owners':dict(owners),'identity_baseline_only':{'stock':identities(actual['stock'])[1],'packed':identities(actual['packed'])[1],**{ver:identities(r.stdout)[1] for ver,r in refs.items()}}}
        else:
            p=m['packed']['audit']/'actual-packed-plan.txt';t=p.read_text()
            assert t.startswith('schema=1 status=ordinary ') and 'ROOT ' not in t
            assert not m['packed']['info']['packed_calls'] and '__packed_literal_pool_v1' not in m['packed']['info']['fields']
            assert m['packed']['info']['fields']==m['stock']['info']['fields']
            note={'ordinary_plan':t.strip()}
            assert actual['stock']==refs['3.12.13'].stdout==refs['3.9.25'].stdout
        control_results[id]=note;dump(receipts/('control-'+id+'-result.json'),note)
        print('PACKED_ACTUAL_CONTROL',id,json.dumps(note,sort_keys=True),flush=True)
    except Exception as exc:
        import traceback;traceback.print_exc();control_frontiers.append({'control':id,'stage':stage,'reason':str(exc)});print('PACKED_CONTROL_FRONTIER',id,stage,str(exc),flush=True)
bad=top/'unsupported';bad.mkdir();entry=bad/'entry.py';entry.write_text('print(1)\n')
for i,args in enumerate([
    ['--experimental-packed-literal-trees',entry,'--mode','standalone'],
    ['--native','--experimental-packed-literal-trees',entry,'--mode','jit'],
    ['--native','--experimental-packed-literal-trees',entry,'--onefile'],
]):
    out=bad/f'out-{i}';r=invoke([candidate/'target/release/ryupy',*args,'-o',out],bad,env,90)
    assert r.returncode!=0 and not out.exists(),(args,receipt(r))
    print('PACKED_UNSUPPORTED_MODE_REFUSED',i,receipt(r),flush=True)
qualified=len(results)==2 and not frontiers and len(control_results)==3 and not control_frontiers and all(all(r['materiality']['thresholds'].values()) for r in results.values())
dump(receipts/'summary.json',{'complete':sorted(results),'frontiers':frontiers,'generic_controls':sorted(control_results),'generic_control_frontiers':control_frontiers,'all_pre_registered_materiality':qualified,'no_timing_or_rss':True})
assert qualified,(frontiers,control_frontiers,{id:r['materiality']['thresholds'] for id,r in results.items()})
