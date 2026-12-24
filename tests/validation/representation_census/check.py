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
top=P(os.environ['WORKROOT'])/'repr';top.mkdir();cli=root/'target/release'/('ryupy.exe' if win else 'ryupy')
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


# Actual linked observer output is from the same CLI invocation and emitted bytes used by ILC.
receipts=top.parent/'receipts';receipts.mkdir(exist_ok=True);harness=P(__file__).resolve().parent
def dump(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def build_reader():
    ts=top/'ReadIL';ts.mkdir()
    (ts/'Program.cs').write_bytes((harness/'ReadIL.cs').read_bytes())
    (ts/'ReadIL.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable></PropertyGroup></Project>')
    r=invoke(['dotnet','build','-c','Release','-o','bin-out'],ts,env,300)
    assert r.returncode==0,(receipt(r),r.stdout.decode('utf-8','replace')[-4000:])
    return ts/'bin-out/ReadIL'
reader=build_reader()
def locked_sdists(ids,src):
    selected=[next(row for row in rows if row['id']==ident) for ident in ids]
    expected={'sortedcontainers':('2.4.0','25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88'),'binaryornot':('0.4.4','359501dfc9d40632edc9fac890e19542db1a287bbcfa58175b66658392018061'),'chardet':('5.2.0','1b3b6ff479a8c414bc3fa2c0852995695c4a026dcd6d0633b2dd092ca39c1cf7')}
    locked=src/'locked';(locked/'_dist').mkdir(parents=True)
    for row in selected:
        name,ver=row['pypi'],row['version'];filename,digest,url=lock[name,ver]
        assert (ver,digest)==expected[name] and filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
        print('ACTUAL_LOCKED_SOURCE',name,ver,digest,flush=True)
        archive=locked/'_dist'/filename;assert fetch_projects.download(url,archive)==digest
        fetch_projects.extract(archive,locked/f'{name}-{ver}')
    audit_sources(root,locked,selected)
    return source_dirs(selected,locked)

# Fixed actual data and original package inputs. No source hooks, repeated loops for load scaling,
# or changing the corpus based on a native outcome.
assert invoke(['git','rev-parse','HEAD'],root,env,30).stdout.strip().decode()=='72aa23da344f6bd08b9663d7e0ab9a41af8a050b'
assert invoke(['git','rev-parse','HEAD^{tree}'],root,env,30).stdout.strip().decode()=='63eae2d82557fdced51babdcb36d82a52eae8639'
tracked=invoke(['git','status','--porcelain','--untracked-files=no'],root,env,30).stdout.decode().splitlines()
assert tracked==[' M crates/ryupy-driver/src/lib.rs'],tracked
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[x for x in payload.read_text(encoding='utf-8').splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
embedded_path=json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
embedded=P(embedded_path)
assert embedded.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve() and embedded.is_file()
runtime_sha=H(embedded.read_bytes())
stock_runtime='d2f9ad9938c6860e2b6fbf7b5f1cd068bf52e850d2b243bb682d92ffa003f6c7'
assert runtime_sha==stock_runtime,runtime_sha
print('ACTUAL_STOCK_RUNTIME_IDENTITY',runtime_sha,flush=True)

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
# Exact prior real non-executed binary corpus, not a generated benchmark.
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
entries['binaryornot-full-wheel-classification']="from binaryornot.check import is_binary\n\nwith open(\"files.tsv\", \"r\", encoding=\"utf-8\") as stream:\n    for row in stream.read().splitlines():\n        columns = row.split(\"\\t\")\n        print(columns[0], is_binary(columns[1]))\n"
results={};frontiers=[]
for ident,entrytext in entries.items():
    stage='prepare';case=top/ident;case.mkdir();src=case/'src';src.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
    audit=receipts/(ident+'-actual');audit.mkdir()
    try:
        if ident=='gharchive-full-hour-ranking':
            incs=locked_sdists(['sortedcontainers'],src)
            (cwd/'repo_ids.tsv').write_bytes(archive_ids)
            assert H(entrytext.encode())=='f5f8545645f9776827922957f63cf2504a89a35b2f76ec5a885e0ddf04c537e3'
        elif ident=='flight-route-aggregation':
            incs=[];(cwd/'flights.csv').write_bytes(flights)
            assert H(entrytext.encode())=='f6ae1650ef709df9986ff44aa5c96bee5b2b1d3e1f05fda0cd1eeb0320a1eda0'
        else:
            assert ident=='binaryornot-full-wheel-classification'
            incs=locked_sdists(['binaryornot','chardet'],src)
            items=binary_corpus(cwd)
        entry=src/'entry.py';entry.write_bytes(entrytext.encode())
        stage='dual CP original full oracle'
        refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,incs))),900) for ver,p in cpbins.items()}
        print('ACTUAL_REPR_CP',ident,{v:receipt(r) for v,r in refs.items()},flush=True)
        for ver,r in refs.items():(audit/('CP-'+ver+'.out')).write_bytes(r.stdout);(audit/('CP-'+ver+'.err')).write_bytes(r.stderr)
        assert eq(*refs.values()) and all(r.returncode==0 and r.stdout and not r.stderr for r in refs.values())
        oracle=(0,refs['3.12.13'].stdout,b'')
        if ident=='gharchive-full-hour-ranking':
            assert len(oracle[1])==1449263 and H(oracle[1])=='687fc9c6a666ecb3d29e239d215109fc96f4eb00b54000db31e0aafcdda7fa23'
        elif ident=='flight-route-aggregation':
            assert len(oracle[1])==22973 and H(oracle[1])=='9e1a1bcce2e48418aa7a9e0c84e7c1b2892a6ebac4fecc8d63b5d43e0b1cd893'
        else:
            from collections import Counter
            lines=oracle[1].decode().splitlines();assert len(lines)==588 and H(oracle[1])=='7f408386a36b8c8924595c977ae2fdc777c63b6e7d87bc59f7a4160a1b3a766d'
            labels=Counter()
            for (name,_),line in zip(items,lines):
                assert line.startswith(name+' ');value=line[len(name)+1:];assert value in ('True','False');labels[value]+=1
            assert labels=={'True':88,'False':500}
        stage='actual NativeAOT CLI final linked MIR/IL capture'
        out=src/'aot'
        args=[cli,'--native','build',entry,'-o',out,*[x for p in incs for x in ('-I',p)],'--aot']
        built=invoke(args,src,dict(env,RYUPY_REPR_AUDIT_DIR=str(audit)),1200)
        print('ACTUAL_REPR_BUILD',ident,receipt(built),flush=True);assert built.returncode==0
        dist=out/'entry.dist';exe=dist/'entry';assert exe.is_file()
        image_header(exe,rid)
        assert not any(p.name=='cpython-provider.json' or p.name.lower().startswith(('libpython','ryupy.cpython')) or p.suffix in ('.py','.pyc','.pyd') for p in dist.rglob('*'))
        rsp,=out.rglob('*.ilc.rsp');runtime_paths=[];main_paths=[]
        for line in rsp.read_text(encoding='utf-8-sig').splitlines():
            raw=line.strip()
            value=raw[3:] if raw.startswith('-r:') else raw
            p=P(value.strip('"'))
            if p.name=='RyuPy.Runtime.dll' and raw.startswith('-r:'):runtime_paths.append(p)
            if p.name=='entry.dll' and p.is_file():main_paths.append(p)
        shutil.copy2(rsp,audit/'actual-input.ilc.rsp')
        runtime,=runtime_paths
        assert H(runtime.read_bytes())==runtime_sha
        observed=audit/'emitted-actual.dll'
        assert observed.is_file() and (audit/'linked-mir.txt').stat().st_size>0
        assert main_paths and all(p.read_bytes()==observed.read_bytes() for p in main_paths),{'resolved':[(str(p),H(p.read_bytes())) for p in main_paths],'actual':H(observed.read_bytes()),'rsp_lines':[q for q in rsp.read_text(encoding='utf-8-sig').splitlines() if 'entry.dll' in q]}
        move=case/'moved';shutil.copytree(dist,move);aot=move/'entry'
        physical_sha=H(exe.read_bytes());assert H(aot.read_bytes())==physical_sha
        shutil.rmtree(src);assert not src.exists()
        stage='actual source removed relocation and loader proof'
        aot_env=dict(clean,PYTHONHOME='/absent',DOTNET_ROOT='/absent')
        r=invoke([aot],cwd,aot_env,900)
        assert (r.returncode,r.stdout,r.stderr)==oracle,receipt(r)
        (audit/'actual-moved.out').write_bytes(r.stdout);(audit/'actual-moved.err').write_bytes(r.stderr)
        l=invoke([aot],cwd,dict(aot_env,LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/'ld')),900)
        assert (l.returncode,l.stdout,l.stderr)==oracle
        ld=list(case.glob('ld.*'));assert ld and all(p.stat().st_size>0 for p in ld)
        assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
        for i,p in enumerate(ld):shutil.copy2(p,audit/f'actual-loader-{i}.txt')
        stage='actual emitted CLR IL and MIR use census'
        parsed=invoke([reader,observed,audit/'actual-il.tsv',audit/'actual-il-summary.json'],top,env,300)
        assert parsed.returncode==0 and not parsed.stdout and not parsed.stderr,(receipt(parsed),parsed.stdout[-2000:])
        il=json.loads((audit/'actual-il-summary.json').read_bytes());assert il['assembly_sha256']==H(observed.read_bytes())
        mir=(audit/'linked-mir.txt').read_text()
        counts={}
        for line in mir.splitlines():
            if line.startswith('REP_COUNT '):
                k,v=line.removeprefix('REP_COUNT ').split('\t');assert k not in counts;counts[k]=int(v)
        assert counts
        functions={};candidate_rows=[]
        for line in mir.splitlines():
            if line.startswith('FN '):
                m=re.match(r'FN (\S+) owner=.*? codegen="([^"]+)" file=',line)
                if m:functions[m[1]]=m[2]
            elif line.startswith('REP_SITE ') and line.endswith(('strict-adjacent-box-unbox-shape','adjacent-literal-unpack-shape-only')):
                candidate_rows.append(line)
        matched=[]
        for line in candidate_rows:
            fid=line.split()[1];name=functions.get(fid)
            method=[m for m in il['methods'] if m['name']==name]
            matched.append({'actual_mir_site':line,'codegen_name':name,'matching_actual_il_methods':method,'physical_candidate_not_proven':True})
        res={'entry_sha':H(entrytext.encode()),'oracle_B':len(oracle[1]),'oracle_sha':H(oracle[1]),'source_removed':True,'loader_no_cpython_or_coreclr':True,
            'actual_native_sha':physical_sha,'runtime_sha':runtime_sha,'actual_ilc_assembly_sha':il['assembly_sha256'],
            'mir_counts':counts,'il_counts':{k:v for k,v in il.items() if k!='methods'},'candidate_shapes':matched,
            'static_sites_not_execution_or_allocation_bytes':True,'product_optimization':False}
        results[ident]=res;dump(ident,res)
        print('ACTUAL_REPR_EVIDENCE',ident,json.dumps(res,sort_keys=True),flush=True)
    except Exception as exc:
        import traceback;traceback.print_exc();frontiers.append({'ident':ident,'stage':stage,'error':str(exc)});print('ACTUAL_REPR_FRONTIER',ident,stage,str(exc),flush=True)
dump('summary',{'complete':sorted(results),'frontiers':frontiers,'product_optimization':False,'static_shapes_only':True,'no_timing_or_RSS':True})
assert len(results)==3,frontiers
