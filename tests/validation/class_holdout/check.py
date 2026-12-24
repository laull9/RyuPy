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
top=P(os.environ['WORKROOT'])/'p';top.mkdir();cli=root/'target/release'/('ryupy.exe' if win else 'ryupy')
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

# Test-only evidence from official pinned immutable wheel archives. No product changes, install hooks or setup code.
pins={
 "markdown":("3.5.2","Markdown-3.5.2-py3-none-any.whl","d43323865d89fc0cb9b20c75fc8ad313af307cc087e84b657d9eec768eddeadd"),
 "importlib-metadata":("8.7.0","importlib_metadata-8.7.0-py3-none-any.whl","e5dd1551894c77868a30651cef00984d50e1002d06942a7101d34870c5f02afd"),
 "zipp":("3.23.0","zipp-3.23.0-py3-none-any.whl","071652d6115ed432f5ce1d34c336c0adfd6a884660d1e9712a256d3d3bd4b14e"),
 "pyfiglet":("1.0.2","pyfiglet-1.0.2-py3-none-any.whl","889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea"),
 "certifi":("2024.8.30","certifi-2024.8.30-py3-none-any.whl","922820b53db7a7257ffbda3f597266d435245903d80737e34f8a45ff3e3230d8"),
 "tzdata":("2025.2","tzdata-2025.2-py2.py3-none-any.whl","1a403fada01ff9221ca8044d701868fa132215d84beb92242d9acd2147f667a8")}
def portable(s):
    assert s and len(s)<=1024 and s.isascii()
    for c in s.split('/'):
        assert c not in ('','.','..') and len(c)<=255 and not c.endswith(('.',' ')) and all(ord(ch)>=32 and ord(ch)!=127 and ch not in '\\:<>\"|?*' for ch in c),s
        assert not re.fullmatch(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|CLOCK\$|COM[1-9]|LPT[1-9]',c.split('.')[0].rstrip(' ').upper()),s
def validate_record(files,record):
    listed=set()
    for row in csv.reader(io.StringIO(files[record].decode('utf-8'),newline='')):
        assert len(row)==3
        p,d,n=row;portable(p);assert p not in listed and p in files;listed.add(p)
        if p==record: assert not d and not n;continue
        assert d=='sha256='+base64.urlsafe_b64encode(hashlib.sha256(files[p]).digest()).rstrip(b'=').decode() and n==str(len(files[p])),p
    assert listed==files.keys()
def wheel(name,dest):
    version,filename,digest=pins[name]
    with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/{version}/json',timeout=40) as r: m=json.load(r)
    a,=[a for a in m['urls'] if a['filename']==filename]
    assert urlparse(a['url']).hostname=='files.pythonhosted.org' and a['digests']['sha256']==digest and a['size']<4*1024*1024
    p=dest.parent/filename;assert fetch_projects.download(a['url'],p)==digest
    files={};keys={};total=0
    with zipfile.ZipFile(p) as z:
        assert len(z.infolist())<=4096
        for i in z.infolist():
            path=i.filename.rstrip('/') if i.is_dir() else i.filename
            portable(path)
            # Archive entries must be a regular file/dir with no unsafe aliases.
            k=stat.S_IFMT(i.external_attr>>16)
            assert k in ((0,stat.S_IFDIR) if i.is_dir() else (0,stat.S_IFREG)),path
            assert i.file_size<=16*1024*1024;total+=i.file_size;assert total<=64*1024*1024
            for n in range(1,len(path.split('/'))+1):
                prefix='/'.join(path.split('/')[:n]);old=keys.setdefault(prefix.lower(),prefix);assert old==prefix
            if not i.is_dir():
                assert path not in files;files[path]=z.read(i);assert len(files[path])==i.file_size
    record,=[n for n in files if n.endswith('.dist-info/RECORD') and n.count('/')==1]
    assert all('/' in n for n in files);validate_record(files,record)
    # Negative integrity controls only on own known synthetic bytes in memory.
    other=next(n for n in files if n!=record and files[n])
    for wrong in (dict(files,**{other:bytes([files[other][0]^1])+files[other][1:]}),dict(files,**{'unlisted-control.txt':b'control'})):
        try:validate_record(wrong,record)
        except AssertionError:pass
        else:raise AssertionError('RECORD accepted changed/extra bytes')
    dest.mkdir();assert not list(dest.iterdir())
    for n,content in files.items():
        path=dest.joinpath(*n.split('/'));path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write(content)
    print('WHEEL_INVENTORY',name,len(files),total,digest,record,flush=True)
    return files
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


# 04672d1实际非TextIO业务只读发现：累积managed bytes与合格JIT allocation stack，非CPU/峰RSS/速度。
import collections,statistics
receipts=top.parent/'receipts';receipts.mkdir();harness=P(__file__).resolve().parent
def dump(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def build_tool(name,pkg):
    ts=top/name;ts.mkdir();(ts/'Program.cs').write_bytes((harness/(name+'.cs')).read_bytes())
    reference='<ItemGroup><PackageReference Include="Microsoft.Diagnostics.Tracing.TraceEvent" Version="[3.1.21]"/></ItemGroup>' if pkg else ''
    (ts/(name+'.csproj')).write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup>'+reference+'</Project>')
    r=invoke(['dotnet','build','-c','Release','-o','bin-out'],ts,env,300);assert r.returncode==0,receipt(r)
    if pkg:
        sha512=json.loads((ts/'obj/project.assets.json').read_bytes())['libraries']['Microsoft.Diagnostics.Tracing.TraceEvent/3.1.21']['sha512']
        assert sha512=='/OrJFKaojSR6TkUKtwh8/qA9XWNtxLrXMqvEb89dBSKCWjaGVTbKMYodIUgF5deCEtmd6GXuRerciXGl5bhZ7Q=='
        print('STACK_PARSER_SHA512',sha512,flush=True)
    return ts/'bin-out'/name
parser=build_tool('TraceReadStack',True);cal=build_tool('StackCalibration',False)
def trace(exe,args,cwd,e,p,expected):
    opts=dict(e,DOTNET_EnableEventPipe='1',DOTNET_EventPipeConfig='Microsoft-Windows-DotNETRuntime:0x40000019:5',DOTNET_EventPipeEnableStackwalk='1',DOTNET_EventPipeOutputPath=str(p),DOTNET_EventPipeCircularMB='256')
    proc=sp.Popen([exe,*args],cwd=cwd,env=opts,stdout=sp.PIPE,stderr=sp.PIPE)
    try: out,err=proc.communicate(timeout=900)
    except sp.TimeoutExpired:
        proc.kill();proc.communicate();raise
    assert (proc.returncode,out,err)==expected and p.is_file(),(proc.returncode,out[:500],err[:1000],str(p))
    r=invoke([parser,p],top,env,900);assert r.returncode==0,receipt(r)
    data=json.loads(r.stdout);data['actual_pid']=proc.pid
    assert data['rawLost']==0 and data['records']==data['rawCount'] and set(data['rawPids'])==set(data['pids'])=={proc.pid}
    assert data['records']>0 and data['unnamed']==0
    p.unlink()
    for f in p.parent.glob(p.stem+'*.etlx'):f.unlink()
    return data
for mode,t,marker,other in [('int','System.Int32[]','IntAllocSite','ShortAllocSite'),('short','System.Int16[]','ShortAllocSite','IntAllocSite')]:
    r=trace(cal,[mode],top,env,top/(mode+'.nettrace'),(0,b'ok\n',b''))
    assert r['records']>=300 and r['types'].get(t,0)/r['records']>=0.90 and r['calibration'].get(t+'|'+marker,0)/r['types'][t]>=0.90 and r['calibration'].get(t+'|'+other,0)==0
    dump('cal-'+mode,r);print('STACK_REAL_CAL',mode,r['actual_pid'],r['rawCount'],r['records'],r['rawLost'],r['calibration'],flush=True)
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
assert invoke(['git','rev-parse','HEAD'],root,env,30).stdout.strip().decode()=='04672d1f3009b15cea5bd85069723c6fe0c21b2c'
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[x for x in payload.read_text(encoding='utf-8').splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
embedded_path=json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
embedded=P(embedded_path)
assert embedded.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve() and embedded.is_file()
runtime_sha=H(embedded.read_bytes())
print('REAL_DISCOVERY_EXACT_RUNTIME',runtime_sha,flush=True)

frozen_data=P(os.environ['GITHUB_WORKSPACE'])/'data'
assert invoke(['git','rev-parse','HEAD'],frozen_data,env,30).stdout.strip().decode()=='e82854dd24b0008a2f5b5d4ba881cdd0cbdfa612'
fixed={}
for line in (frozen_data/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        n,v,f,d,u=line.split('\t');fixed[n,v]=(f,d,u)
for n,v in [('sortedcontainers','2.4.0'),('tabulate','0.9.0'),('toml','0.10.2')]:
    assert fixed[n,v]==lock[n,v]
raw=invoke(['git','ls-tree','-r','-l','-z','HEAD'],frozen_data,env,30);assert raw.returncode==0
inventory=[]
for r in raw.stdout.split(b'\0'):
    if not r:continue
    head,path=r.split(b'\t',1);mode,typ,blob,size=head.decode().split();name=path.decode()
    if typ=='blob' and mode in ('100644','100755'):
        assert '\t' not in name and '\n' not in name and size.isdecimal()
        inventory.append('\t'.join([name,size,blob]))
assert len(inventory)>1000
inventory_bytes=('\n'.join(inventory)+'\n').encode()
assert len(inventory)==7919 and H(inventory_bytes)=='b314e6b25a20507141243eb56d6fb175d6f0920342b516fcfac5894b5749f128'
table=[line for line in inventory if line.split('\t')[0].startswith('runtime/RyuPy.Runtime/') and line.split('\t')[0].endswith('.cs')]
assert len(table)>=500
table_bytes=('\n'.join(table)+'\n').encode();cargo=(frozen_data/'Cargo.lock').read_bytes()
assert H(cargo)=='a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db'
print('REAL_DATA',json.dumps({'tracked_entries':len(inventory),'tracked_bytes':len(inventory_bytes),'tracked_scalars':len(inventory_bytes.decode()),'tracked_CR':inventory_bytes.count(b'\r'),'tracked_input_sha':H(inventory_bytes),'table_rows':len(table),'table_bytes':len(table_bytes),'table_scalars':len(table_bytes.decode()),'table_CR':table_bytes.count(b'\r'),'table_sha':H(table_bytes),'cargo_bytes':len(cargo),'cargo_scalars':len(cargo.decode()),'cargo_CR':cargo.count(b'\r'),'cargo_sha':H(cargo)}),flush=True)

entries={
'sorted-inventory-postspan':'from sortedcontainers import SortedList,SortedDict,SortedSet\nsizes=SortedList()\nfiles=SortedDict()\nblobs=SortedSet()\ntotal=0\nwith open("tracked.tsv",encoding="utf-8") as f:\n    for line in f.read().splitlines():\n        name,size,blob=line.split("\\t")\n        size=int(size)\n        files[name]=(size,blob)\n        sizes.add((size,name))\n        blobs.add(blob)\n        total+=size\nprint(len(files),len(blobs),total,sizes.bisect_left((4096,"")))\nprint(sizes[0],sizes[len(sizes)//2],sizes[-1])\nremoved=0\nfor name in list(files):\n    if name.startswith("tests/"):\n        size,blob=files.pop(name)\n        sizes.remove((size,name))\n        removed+=size\nprint(len(files),len(sizes),total-removed,sizes[-3:])\n',
'pyfiglet-bundled-font-gallery':'''from pyfiglet import Figlet, FigletError
with open("fonts.list","rb") as stream:
    fonts=stream.read().decode("ascii").splitlines()
print(len(fonts))
for font in fonts:
    print(font)
    try:
        renderer=Figlet(font=font)
        print(renderer.renderText("hi"),end="")
    except FigletError as error:
        print("figlet-error",type(error).__name__,str(error))
'''
}
# Each independently complete original output is a necessary prerequisite to profiling.
results={};frontiers=[]
for ident,entrytext in entries.items():
    stage='prepare';case=top/ident;case.mkdir();src=case/'src';src.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
    try:
        if ident=='sorted-inventory-postspan':
            incs=locked_sdists(['sortedcontainers'],src);(cwd/'tracked.tsv').write_bytes(inventory_bytes)
        else:
            incs=locked_sdists(['pyfiglet'],src)
            roots=[P(path)/'pyfiglet/fonts' for path in incs if (P(path)/'pyfiglet/fonts').is_dir()]
            fontdir,=roots
            inventory=[]
            for file in sorted(fontdir.iterdir(),key=lambda p:p.name):
                if file.suffix not in ('.flf','.tlf'):continue
                assert file.is_file() and not file.is_symlink() and file.name.isascii()
                inventory.append({'file':file.name,'size':file.stat().st_size,'sha256':H(file.read_bytes())})
            names=sorted(set(P(item['file']).stem for item in inventory));assert names and all(name and '\n' not in name and '\r' not in name for name in names)
            manifest=('\n'.join(names)+'\n').encode('ascii')
            (cwd/'fonts.list').write_bytes(manifest)
            print('ORIGINAL_FONT_GALLERY_INPUT',len(inventory),len(names),sum(item['size'] for item in inventory),H(manifest),flush=True)
            dump('original-font-data',{'files':inventory,'names':names,'manifest_sha':H(manifest)})
        entry=src/'entry.py';entry.write_bytes(entrytext.encode())
        stage='dual CP'
        refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,incs))),900) for ver,p in cpbins.items()}
        print('REAL_NONIO_CP',ident,{v:receipt(r) for v,r in refs.items()},flush=True)
        for ver,r in refs.items():(receipts/(ident+'-CP-'+ver+'.out')).write_bytes(r.stdout);(receipts/(ident+'-CP-'+ver+'.err')).write_bytes(r.stderr)
        assert eq(*refs.values()) and all(r.returncode==0 and r.stdout and not r.stderr for r in refs.values())
        oracle=(0,refs['3.12.13'].stdout,b'')
        if ident=='sorted-inventory-postspan':assert H(oracle[1])=='77b2bbf602dca2f5c29ff9bdfda2ebadee1e0392218354d428cfe69417863f9a'
        targets={}
        for mode in ('jit','aot'):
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
            (receipts/(ident+'-'+mode+'.out')).write_bytes(r.stdout);(receipts/(ident+'-'+mode+'.err')).write_bytes(r.stderr)
            assert (r.returncode,r.stdout,r.stderr)==oracle
        stage='AOT loader audit'
        aot=targets['aot'];r=invoke([aot],cwd,dict(mode_env['aot'],PYTHONHOME='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/'ld')),900)
        assert (r.returncode,r.stdout,r.stderr)==oracle
        ld=list(case.glob('ld.*'));assert ld and all(p.stat().st_size>0 for p in ld)
        assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
        stats={};traces=[]
        for mode,target in targets.items():
            values=[];methods=[]
            for i in range(3):
                stage=f'{mode} cumulative {i}'
                statfile=case/f'{mode}-{i}.json';r=invoke([target],cwd,dict(mode_env[mode],RYUPY_STATS=str(statfile)),900)
                assert (r.returncode,r.stdout,r.stderr)==oracle and statfile.is_file()
                d=json.loads(statfile.read_bytes());v=d['alloc_bytes']
                assert isinstance(v,(int,float)) and int(v)==v and 0<v<2**53 and (d['jit_methods']==0 if mode=='aot' else d['jit_methods']>0)
                values.append(int(v));methods.append(d['jit_methods'])
                if mode=='jit':
                    stage=f'JIT allocation sampled {i}';t=trace(target,[],cwd,mode_env[mode],case/f'jit-{i}.nettrace',oracle)
                    assert t['records']>=100 and t['withStack']/t['records']>=.95 and t['resolved']/t['records']>=.95 and t['runtimeResolved']/t['records']>=.80, (ident,'stack coverage',t['records'],t['withStack'],t['resolved'],t['runtimeResolved'])
                    traces.append(t)
            stats[mode]={'alloc_bytes':values,'jit_methods':methods}
        disk={'entry_sha':H(entry.read_bytes()) if entry.exists() else H(entrytext.encode()),'stdout_sha':H(oracle[1]),'stdout_B':len(oracle[1]),'stats':stats,'jit_traces':traces}
        results[ident]=disk;dump(ident,disk)
        def top_counts(c):return dict(sorted(c.items(),key=lambda x:-x[1])[:12])
        print('REAL_NONIO_RESULT',ident,json.dumps({'managed':stats,'traces':[{k:r[k] for k in ('actual_pid','records','rawLost','withStack','resolved','runtimeResolved')}|{'top_types':top_counts(r['types']),'top_runtime_frames':top_counts(r['runtimeFrames'])} for r in traces]},ensure_ascii=False),flush=True)
    except Exception as exc:
        import traceback;traceback.print_exc();frontiers.append({'ident':ident,'stage':stage,'error':str(exc)});print('REAL_NONIO_FRONTIER',ident,stage,str(exc),flush=True)

# Independent prospective class-heavy holdout; the earlier 3-workload common gate remains red.
# Exact prior real Chardet nearest-frame counts, from run51466545880/job159044788994.
chardet_ticks=[185281,185283,185280]
chardet_methods={
'RyuPy.Runtime.PyTypingGenericMetadata.ClassAttribute(class RyuPy.Runtime.PyClass,class System.String,class System.Object&)':[19758,19559,19751],
'RyuPy.Runtime.PyTypingGenericClass.Attribute(class RyuPy.Runtime.PyClass,class System.String,class System.Object&)':[19353,19421,19322],
'RyuPy.Runtime.PyEnum.TryGetClassAttr(class RyuPy.Runtime.PyClass,class System.String,class System.Object&)':[19629,19614,19582]
}
assert all(all(n>=.05*t for n,t in zip(ns,chardet_ticks)) for ns in chardet_methods.values())
shared={}
ranks={}
for ident,result in results.items():
    counters=[]
    for trace_data in result['jit_traces']:
        count=collections.Counter()
        for label,n in trace_data['runtimeFrames'].items():
            method=label.split('|',1)[1].split(' <- ',1)[0];count[method]+=n
        counters.append(count)
    ticks=[t['records'] for t in result['jit_traces']]
    methods={method:{'counts':[c[method] for c in counters],'ticks':ticks} for method in set(counters[0])|set(chardet_methods)}
    ranks[ident]=dict(sorted(methods.items(),key=lambda x:-x[1]['counts'][0])[:20])
    print('CLASS_HOLDOUT_METHOD_TOP',ident,json.dumps(ranks[ident]),flush=True)
    for method,ch in chardet_methods.items():
        row=methods[method]
        if all(n>=.05*t for n,t in zip(row['counts'],ticks)):
            shared.setdefault(method,{'chardet':{'counts':ch,'ticks':chardet_ticks}})[ident]=row
notes={'complete':sorted(results),'frontiers':frontiers,'prior_three_business_gate':False,'new_class_holdout_candidates':shared,'top':ranks}
dump('class-holdout-discovery',notes);print('CLASS_HOLDOUT_DISCOVERY',json.dumps(notes,ensure_ascii=False),flush=True)
assert shared,'独立类密集holdout与原Chardet相同通用最近方法门未达，保持原始负结果，不晋升'
