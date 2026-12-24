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



# 同一真实应用/固定实际数据，stock/candidate各fresh迁移产物，交错累计managed allocation而非时间。
import collections,statistics
receipts=top.parent/'receipts';receipts.mkdir()
def dump(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
harness=P(__file__).resolve().parent
candidate_root=P(os.environ['GITHUB_WORKSPACE'])/'candidate'
products={'stock':root,'candidate':candidate_root}
clis={arm:p/'target/release/ryupy' for arm,p in products.items()}
actual_runtime={}
for arm,p in products.items():
    assert invoke(['git','rev-parse','HEAD'],p,env,30).stdout.strip().decode()==os.environ['STOCK' if arm=='stock' else 'CANDIDATE']
    payload,=list((p/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
    declarations=payload.read_text(encoding='utf-8').splitlines()
    declaration,=[line for line in declarations if line.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
    embedded_path=json.loads(declaration.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
    runtime=P(embedded_path)
    assert runtime.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
    assert runtime.is_file() and runtime.is_relative_to(p/'target/release/build')
    actual_runtime[arm]=H(runtime.read_bytes())
    print('AB_CARGO_EMBEDDED_RUNTIME',arm,str(runtime.relative_to(p)),actual_runtime[arm],flush=True)
assert actual_runtime['stock']!=actual_runtime['candidate']
assert (candidate_root/'tests/projects/lock.tsv').read_bytes()==(root/'tests/projects/lock.tsv').read_bytes()
print('AB_RUNTIME_IDENTITY',actual_runtime,flush=True)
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
# 自然独立的真实文件业务：固定VSCode 1.95.3原依赖树，非重复/放大合成输入。
url='https://raw.githubusercontent.com/microsoft/vscode/f1a4fb101478ce6ec82fe9627c43efbf9e98c813/package-lock.json'
with urllib.request.urlopen(url,timeout=60) as response:
    assert urlparse(response.geturl()).hostname=='raw.githubusercontent.com'
    raw_json=response.read(701984)
assert len(raw_json)==701983
assert hashlib.sha1(b'blob 701983\0'+raw_json).hexdigest()=='a8ced2d9734935b738030cb866db3e8ce28ec08a'
print('REAL_JSON_LOCK_DATA',json.dumps({'official_commit':'f1a4fb101478ce6ec82fe9627c43efbf9e98c813','git_blob':'a8ced2d9734935b738030cb866db3e8ce28ec08a','bytes':len(raw_json),'sha256':H(raw_json),'unicode_scalars':len(raw_json.decode('utf-8')),'CR':raw_json.count(b'\r')}),flush=True)
entries={
'sorted-inventory':b'from sortedcontainers import SortedList,SortedDict,SortedSet\nsizes=SortedList()\nfiles=SortedDict()\nblobs=SortedSet()\ntotal=0\nwith open("tracked.tsv",encoding="utf-8") as f:\n    for line in f.read().splitlines():\n        name,size,blob=line.split("\\t")\n        size=int(size)\n        files[name]=(size,blob)\n        sizes.add((size,name))\n        blobs.add(blob)\n        total+=size\nprint(len(files),len(blobs),total,sizes.bisect_left((4096,"")))\nprint(sizes[0],sizes[len(sizes)//2],sizes[-1])\nremoved=0\nfor name in list(files):\n    if name.startswith("tests/"):\n        size,blob=files.pop(name)\n        sizes.remove((size,name))\n        removed+=size\nprint(len(files),len(sizes),total-removed,sizes[-3:])\n',
'text-table':b'from tabulate import tabulate\nwith open("source-manifest.tsv","r") as stream:\n    rows=[line.split("\\t") for line in stream.read().splitlines()]\nprint(tabulate(rows,headers=["file","bytes","blob"],tablefmt="github"))\n',
'toml-file':b'import toml\nprint(toml.load("Cargo.lock"))\n',
'json-dependency-lock':b'import json\nwith open("package-lock.json",encoding="utf-8") as stream:\n    lock=json.load(stream)\npackages=lock["packages"]\nversions=set()\nversioned=0\ndev=0\noptional=0\nedges=0\nfor name,pkg in packages.items():\n    v=pkg.get("version")\n    if v is not None:\n        versions.add(v)\n        versioned+=1\n    if pkg.get("dev",False):\n        dev+=1\n    if pkg.get("optional",False):\n        optional+=1\n    edges+=len(pkg.get("dependencies",{}))\nroot=packages[""]\nprint(lock["name"],lock["lockfileVersion"],len(packages),versioned,len(versions),dev,optional,edges,len(root.get("dependencies",{})),len(root.get("devDependencies",{})))\n'
}

assert H(raw_json)=='434963b1ab28ea95f72e6935dc33f71e34f396f7d62ff0f0d9c5a69f3d2fc94a'
expected_cp={
'sorted-inventory':'77b2bbf602dca2f5c29ff9bdfda2ebadee1e0392218354d428cfe69417863f9a',
'text-table':'5fcb6d8dc75f8bfff12961cc70650a4667e5b2595045cdce0f88aedd3b485e21',
'toml-file':'91efa83416636846d201e17b4e41e1dc512e88ebfa18792f631a06cd5550a408',
'json-dependency-lock':'989b0818593ebda391554454029b0a8f82e9947ad90dc185d7959107f5d19d00'}
def output_tuple(r):return (r.returncode,r.stdout,r.stderr)
def both_products(case,src,entry,incs,modes=('jit','aot')):
    targets={}
    for arm,cli_path in clis.items():
        for mode in modes:
            out=src/(arm+'-'+mode);args=[cli_path,'--native','build',entry,'-o',out,*[x for p in incs for x in ('-I',p)]]
            if mode=='aot':args+=['--aot']
            elif mode=='onefile':args+=['--onefile']
            built=invoke(args,src,env,900)
            print('AB_BUILD',case.name,arm,mode,receipt(built),flush=True);assert built.returncode==0
            dist=out/(entry.stem+'.dist') if mode=='aot' else out/(entry.stem+'.onefile') if mode=='onefile' else out;exe=dist/entry.stem;assert exe.is_file()
            if mode=='onefile':assert list(dist.iterdir())==[exe],list(dist.iterdir())
            image_header(exe,rid)
            assert not any(p.name=='cpython-provider.json' or p.name.lower().startswith(('libpython','ryupy.cpython')) for p in dist.rglob('*'))
            if mode!='jit':
                assert not any(p.suffix in ('.py','.pyc','.pyd') for p in dist.rglob('*'))
                rsp,=[r for r in out.rglob('*.ilc.rsp') if b'RyuPy.Runtime.dll' in r.read_bytes() and (entry.stem+'.dll').encode() in r.read_bytes()]
                paths=[]
                for line in rsp.read_text(encoding='utf-8-sig').splitlines():
                    if line.strip().startswith('-r:'):
                        p=P(line.strip()[3:].strip('"'))
                        if p.name=='RyuPy.Runtime.dll':paths.append(p)
                runtime,=paths;assert runtime.is_file() and (entry.stem+'.dll').encode() in rsp.read_bytes()
            else:
                runtime,=dist.rglob('RyuPy.Runtime.dll')
            assert H(runtime.read_bytes())==actual_runtime[arm],(arm,mode,H(runtime.read_bytes()),actual_runtime[arm])
            dest=case/('moved-'+arm+'-'+mode)
            if mode=='onefile':dest.mkdir();shutil.copy2(exe,dest/exe.name)
            else:shutil.copytree(dist,dest)
            targets[arm,mode]=dest/exe.name
            print('AB_REAL_PRODUCT',case.name,arm,mode,H(exe.read_bytes()),H(runtime.read_bytes()),flush=True)
    shutil.rmtree(src);assert not src.exists()
    return targets
def mode_env(mode,clean):
    e=dict(clean)
    if mode=='jit':e['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
    return e
all_results={}
for ident,entrytext in entries.items():
    case=top/ident;case.mkdir();src=case/'src';src.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
    if ident=='sorted-inventory':
        incs=locked_sdists(['sortedcontainers'],src);(cwd/'tracked.tsv').write_bytes(inventory_bytes)
    elif ident=='text-table':
        incs=locked_sdists(['tabulate'],src);(cwd/'source-manifest.tsv').write_bytes(table_bytes)
    elif ident=='toml-file':
        incs=locked_sdists(['toml'],src);(cwd/'Cargo.lock').write_bytes(cargo)
    else:
        incs=[];(cwd/'package-lock.json').write_bytes(raw_json)
    entry=src/'entry.py';entry.write_bytes(entrytext)
    refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,incs))),180) for ver,p in cpbins.items()}
    assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr for r in refs.values())
    ref=refs['3.12.13'];assert H(ref.stdout)==expected_cp[ident]
    print('AB_ORIGINAL_CP',ident,receipt(ref),flush=True)
    targets=both_products(case,src,entry,incs)
    # Separate ordinary source-free directory AOT loader audit; never collects allocation stats.
    for arm in ('stock','candidate'):
        lddir=case/('loader-'+arm);lddir.mkdir()
        r=invoke([targets[arm,'aot']],cwd,dict(mode_env('aot',clean),PYTHONHOME='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(lddir/'ld')),180)
        assert eq(r,ref)
        ld=list(lddir.glob('ld.*'));assert ld and all(p.stat().st_size>0 for p in ld)
        assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
        print('V16_ACTUAL_DIRECTORY_LOADER',ident,arm,len(ld),flush=True)
    scores={}
    for mode in ('jit','aot'):
        values={'stock':[],'candidate':[]}
        e=mode_env(mode,clean)
        for i in range(5):
            order=('stock','candidate') if i%2==0 else ('candidate','stock')
            for arm in order:
                binary=targets[arm,mode];stat=case/f'{mode}-{i}-{arm}.stats.json'
                r=invoke([binary],cwd,dict(e,RYUPY_STATS=str(stat)),180)
                assert eq(r,ref) and stat.is_file(),(ident,mode,arm,receipt(r))
                score=json.loads(stat.read_bytes());v=score['alloc_bytes']
                assert isinstance(v,(int,float)) and int(v)==v and 0<v<2**53 and (score['jit_methods']==0 if mode=='aot' else score['jit_methods']>0)
                values[arm].append(int(v))
        med={arm:statistics.median(v) for arm,v in values.items()}
        saved=med['stock']-med['candidate']
        row={'exact_cumulative_managed_bytes':values,'median':med,'saved_median':saved,'fraction_reduction':saved/med['stock'],'all_paired_less':all(b<a for a,b in zip(values['stock'],values['candidate']))}
        scores[mode]=row
        print('AB_REAL_ALLOC',ident,mode,json.dumps(row,sort_keys=True),flush=True)
    all_results[ident]={'entry_sha':H(entrytext),'stdout_sha':H(ref.stdout),'stdout_B':len(ref.stdout),'modes':scores}
    dump(ident,all_results[ident])
dump('all-apps',all_results)
# 严格阈先于代码与执行：两主真实应用AOT各>=5%且>=128KiB累计managed减少；两个低占比控制不刻意要收益。
material=[]
for ident in ('sorted-inventory','json-dependency-lock'):
    x=all_results[ident]['modes']['aot'];ok=x['saved_median']>=128*1024 and x['fraction_reduction']>=.05 and x['all_paired_less'];material.append(ok)
    print('AB_PREREGISTERED_MAIN',ident,ok,flush=True)
for ident in ('text-table','toml-file'):
    # 用户允许不提升，但保完整正确性，累计分配中位数不退化。
    assert all(all_results[ident]['modes'][mode]['saved_median']>=0 for mode in ('jit','aot'))
print('AB_MAIN_GATE',material,flush=True)
# 即使分配门红，仍完成独立真实I/O正负/旧路径行为分类，不把旧CP边界冒作新等价。
case=top/'io-controls';case.mkdir();src=case/'src';src.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
entry=src/'entry.py';entry.write_bytes((harness/'io_control.py').read_bytes())
fixtures={
"utf8.txt":"\uFEFFA\r\n猫\r🎉\n\0e\u0301\r\n\U0010FFFFZ\r".encode(),
"ascii.txt":b"A\r\nB\rC\n\x00D\r",
"latin.txt":bytes([65,13,10,255,13,128,10,0,90,13]),
"clean-utf8.txt":"A猫🎉e\u0301\0\nZ".encode(),
"clean-ascii.txt":b"AB\x00\nZ",
"clean-latin.txt":bytes([65,255,128,0,10,90]),
"bad-leading.bin":bytes([65,0x80,90]),
"bad-continuation.bin":bytes([65,0xe2,0x28,0xa1,90]),
"bad-scalar.bin":bytes([65,0xf4,0x90,0x80,0x80,90]),
"bad-truncated.bin":bytes([65,0xc2]),
"bad-overlong.bin":bytes([65,0xe0,0x80,0x80,90]),
"bad-surrogate-cr.bin":bytes([13,0xed,0xa0,0x80,90]),
"bad-ascii.bin":bytes([65,255,90]),
}
for name,content in fixtures.items():(cwd/name).write_bytes(content)
modes=['valid-null','valid-empty','valid-lf','valid-cr','valid-crlf','linear-cookie','malformed-type','malformed-position']
refs={mode:{ver:invoke([p,'-SB',entry,mode],cwd,clean,90) for ver,p in cpbins.items()} for mode in modes}
targets=both_products(case,src,entry,[])
checks={}
for mode in modes:
    cp=refs[mode];assert all(x.returncode==0 and not x.stderr for x in cp.values()),(mode,{v:receipt(x) for v,x in cp.items()})
    result={f'{a}-{m}':invoke([target,mode],cwd,mode_env(m,clean),90) for (a,m),target in targets.items()}
    existing={}
    for m in ('jit','aot'):
        stock=result['stock-'+m];candidate=result['candidate-'+m]
        assert stock.returncode==0 and candidate.returncode==0 and not stock.stderr and not candidate.stderr and eq(stock,candidate),(mode,m,receipt(stock),receipt(candidate))
        existing[m]=all(eq(stock,x) for x in cp.values())
        if mode in ('linear-cookie','malformed-type'):assert existing[m],(mode,m,receipt(stock),{v:receipt(r) for v,r in cp.items()})
    print('AB_IO_CONTROL',mode,'old_cp_equal',existing,'both_old_candidate_equal',True,'stock',receipt(result['stock-aot']), 'CP312',receipt(cp['3.12.13']),flush=True)
    checks[mode]={'old_cp_equal':existing,'actual_cp':{v:receipt(r) for v,r in cp.items()},'actual_native':{k:receipt(r) for k,r in result.items()}}
dump('io-controls',checks)

# v16相对v15实际组合控制；旧Click、实际codec/BytesIO/类与权限拒绝。不把总差全部归因span。
guards={
 'click-original':('tests/projects/entries/click_sample.py',[],('jit','onefile'),None),
 'codec-registry-original':('tests/validation/native_codec_registry/entry.py',[],('jit','onefile'),None),
 'codec-exclusions-original':('tests/validation/native_codec_registry/exclusions.py',[],('jit','onefile'),b'utf-8-sig known unsupported\nutf-16 known unsupported\ncp1252 known unsupported\nrot13 known unsupported\ndynamic registry unavailable\nBOM efbbbf\n'),
 'io-declaration-original':('tests/validation/native_io_declaration/entry.py',['tests/validation/native_io_declaration/declarations.py'],('jit',),None),
 'io-layout-refusal-original':('tests/validation/native_io_declaration/refuse.py',[],('jit','onefile'),b"constructor refused False b'data'\ncustom allocator refused False b'data'\nroot allocator refused False b'data'\nnative descriptor refused False b'data'\nroot descriptor refused False b'data'\ninstance callbacks []\ndescriptor refused True ['body']\nstorage still usable b'data'\n"),
 'codec-lifecycle-v15':('tests/e2e/phase3/stdlib_codec_stream_lifecycle.py',[],('jit','onefile'),None),
 'bytesio-binding-v15':('tests/e2e/phase3/stdlib_bytesio_close_binding.py',[],('jit','onefile'),None),
 'codec-lifecycle-exclusions-v15':('tests/validation/native_codec_registry/lifecycle_exclusions.py',[],('jit','onefile'),b'utf8 uncertified stream refused []\nutf8 uncertified stream refused []\nascii uncertified stream refused []\nascii uncertified stream refused []\nlatin1 uncertified stream refused []\nlatin1 uncertified stream refused []\n'),
 'class-namespace-v15':('tests/aot/class_namespace_imports/ordinary_math/main.py',[],('jit','onefile'),None),
 'class-generator-v15':('tests/aot/class_generator_scope/lazy/main.py',[],('jit','onefile'),None),
}
guard_results={}
for label,(entry_path,extra,guard_modes,expected) in guards.items():
    case=top/label;case.mkdir();src=case/'src';src.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
    for p in [entry_path,*extra]:
        actual=(root/p).read_bytes();assert actual==(candidate_root/p).read_bytes(),p
        (src/P(p).name).write_bytes(actual)
        print('V13_ORIGINAL_GUARD_SOURCE',label,p,H(actual),flush=True)
    entry=src/P(entry_path).name;incs=[]
    if label=='click-original':
        assert H(entry.read_bytes())=='24188f49ee6c51fc3fec0e9e0eb295ba5163005fcb9c46f61d9df6bea1667eb9'
        assert lock['click','8.1.7'][1]=='ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de'
        incs=locked_sdists(['click'],src)
    if expected is None:
        refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,incs))),180) for ver,p in cpbins.items()}
        assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr for r in refs.values())
        expected=refs['3.12.13'].stdout
        print('V13_ORIGINAL_GUARD_DUAL_CP',label,receipt(refs['3.12.13']),flush=True)
    else:
        print('V13_ORIGINAL_GUARD_NATIVE_REFUSAL_ONLY',label,H(expected),flush=True)
    targets=both_products(case,src,entry,incs,guard_modes)
    guard_results[label]={}
    for (arm,mode),binary in targets.items():
        e=mode_env(mode,clean)
        if mode=='onefile':
            e.update(PYTHONHOME='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/('ld-'+arm)))
        r=invoke([binary],cwd,e,180)
        assert output_tuple(r)==(0,expected,b''),(label,arm,mode,receipt(r))
        if mode=='onefile':
            ld=list(case.glob('ld-'+arm+'.*'));assert len(ld)>=2 and all(p.stat().st_size>0 for p in ld)
            assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
        guard_results[label][arm+'-'+mode]=receipt(r)
        print('V13_ORIGINAL_GUARD_ACTUAL',label,arm,mode,receipt(r),flush=True)
dump('v13-original-guards',guard_results)


# Exact original v16 new relative fixtures: use same source in both arms,
# old behavior is intentionally wrong, candidate accepted context matches dual CP,
# unproved target retains precise failure, not false authorization.
relative_results={}
for label,old_stdout,new_stdout in (
    ('context',b'grove 3\n'*8,None),
    ('unproved',b'local unexpected\n',b'NotImplementedError\n'),
):
    ident='relative-'+label;case=top/ident;case.mkdir();src=case/'src'
    source=candidate_root/'tests/fixtures'/('native_default_relative_'+label);assert source.is_dir()
    shutil.copytree(source,src,ignore=shutil.ignore_patterns('__pycache__'))
    cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False);entry=src/'entry.py'
    for p in sorted(src.rglob('*.py')):print('V16_RELATIVE_ORIGINAL_SRC',label,str(p.relative_to(src)),H(p.read_bytes()),flush=True)
    refs={ver:invoke([p,'-SB',entry],cwd,clean,180) for ver,p in cpbins.items()}
    assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr for r in refs.values())
    cp_output=refs['3.12.13'].stdout
    if label=='context':new_stdout=cp_output
    else:assert cp_output==b'ModuleNotFoundError\n'
    targets=both_products(case,src,entry,[],('jit','onefile'))
    relative_results[label]={'CP':receipt(refs['3.12.13'])}
    for (arm,mode),binary in targets.items():
        e=mode_env(mode,clean)
        if mode=='onefile':
            e.update(PYTHONHOME='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/('ld-'+arm)))
        r=invoke([binary],cwd,e,180);want=old_stdout if arm=='stock' else new_stdout
        assert output_tuple(r)==(0,want,b''),(label,arm,mode,receipt(r))
        if mode=='onefile':
            ld=list(case.glob('ld-'+arm+'.*'));assert len(ld)>=2 and all(p.stat().st_size>0 for p in ld)
            assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
        relative_results[label][arm+'-'+mode]=receipt(r)
        print('V16_RELATIVE_ORIGINAL_ACTUAL',label,arm,mode,receipt(r),flush=True)
dump('v16-relative-guards',relative_results)

assert all(material),'两个指定实际主业务未共同达到累计managed分配门，不晋升'
