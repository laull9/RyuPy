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


import email,configparser
case=top/'metadata';case.mkdir();src=case/'s';src.mkdir();cwd=case/'cwd';cwd.mkdir();neutral=case/'neutral';neutral.mkdir()
md=src/'installed-markdown';files=wheel('markdown',md)
deps=[src/'installed-importlib-metadata',src/'installed-zipp']
d1=wheel('importlib-metadata',deps[0]);d2=wheel('zipp',deps[1])
def headers(files):
    n,=[x for x in files if x.endswith('.dist-info/METADATA')]
    return email.message_from_bytes(files[n])
def requirements(h):return [''.join(x.split()).replace("'",'"').lower() for x in h.get_all('Requires-Dist',[]) if 'extra ==' not in x and 'extra==' not in x]
assert any(x=='importlib-metadata>=4.4;python_version<"3.10"' for x in requirements(headers(files)))
assert 'zipp>=3.20' in requirements(headers(d1)) and not requirements(headers(d2))
e,=[p for p in files if p.endswith('.dist-info/entry_points.txt')]
groups=configparser.ConfigParser(interpolation=None);groups.read_string(files[e].decode())
print('ENTRY_POINTS_ORIGINAL',e,repr(files[e]),flush=True)
assert 'markdown.extensions' in groups
targets=sorted({v.split(':')[0].strip() for v in groups['markdown.extensions'].values()})
print('SELECTED_ORIGINAL_TARGETS',targets,flush=True)
entry=src/'app.py';source=root/'tests/projects/entries/markdown_sample.py';shutil.copyfile(source,entry);assert entry.read_bytes()==source.read_bytes()
print('ORIGINAL_ENTRY_SHA',H(entry.read_bytes()),flush=True)
clean=worker_env(neutral,False)
refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,[md,*(deps if ver=='3.9.25' else [])]))),90) for ver,p in cpbins.items()}
print('MARKDOWN_ORIGINAL_CP',{v:receipt(r) for v,r in refs.items()},flush=True);assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr for r in refs.values())
a=invoke([cli,'--native','run',entry,'-I',md],cwd,env,180);print('MARKDOWN_DEFAULT_JIT',eq(a,refs['3.12.13']),receipt(a),flush=True)
request=src/'meta.json';request.write_text(json.dumps({'schema_version':1,'mode':'closed_snapshot','roots':[{'id':'locked-original','path':str(md)}]}))
explicit=invoke([cli,'--native','run',entry,'-I',md,'--distribution-metadata',request,*[a for t in targets for a in ('--include-module',t)]],cwd,env,180)
print('MARKDOWN_DIRECTORY_METADATA_JIT',eq(explicit,refs['3.12.13']),receipt(explicit),flush=True)

assert eq(a,refs['3.12.13']) and eq(explicit,refs['3.12.13'])
def build(entry,lock,out):return invoke([cli,'--native','build',entry,'--onefile','--wheel-resources',lock,'-o',out],cwd,env,900)
def spec(name,top_level,packages,groups=None):
    _,filename,digest=pins[name]
    out={'wheel':filename,'sha256':digest,'top_level':top_level,'packages':packages}
    if groups is not None:out['metadata']={'entry_point_groups':groups}
    return out
mdspec=spec('markdown','markdown',[],['markdown.extensions'])
cert=src/'installed-certifi';cf=wheel('certifi',cert)
certspec=spec('certifi','certifi',[{'anchor':'certifi','roots':['.']}],[])
lock=src/'product.json';lock.write_text(json.dumps({'schema_version':3,'wheels':[mdspec]}))
def tree_sha(path):return {p.relative_to(path).as_posix():H(p.read_bytes()) for p in path.rglob('*') if p.is_file()}
def check_build(label,entry,config,wheel_files,watched,expected_resources,cp_expected):
    lock.write_text(json.dumps(config));out=src/label;r=build(entry,lock,out)
    print('LOCKED_METADATA_BUILD',label,receipt(r),flush=True);assert r.returncode==0
    dist=out/(entry.stem+'.dist');shell=out/(entry.stem+'.onefile')/entry.stem;inner=dist/entry.stem
    for p in (shell,inner):
        image_header(p,rid)
        if sys.platform=='darwin':sp.run(['/usr/bin/codesign','--verify',p],check=True,capture_output=True)
    assert not any(p.suffix in('.py','.pyc','.pyd') or p.name.lower().startswith(('libpython','ryupy.cpython')) for p in dist.rglob('*'))
    assert any(b'RyuPy.Runtime.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
    auditpath,=out.rglob('wheel-resource-snapshot.json')
    audit=json.loads(auditpath.read_bytes());assert audit['schema_version']==3 and audit['source_authority']=='locked_archive_bytes'
    assert {x['top_level']:x['wheel_sha256'] for x in audit['wheels']}=={x['top_level']:x['sha256'] for x in config['wheels']}
    for wheel in audit['wheels']:
        name=wheel['top_level']
        assert wheel['metadata_entry_point_groups']==watched[name]
        if name=='markdown':assert set(wheel['metadata_hard_modules'])=={'markdown',*targets}
    meta,=out.rglob('distribution-metadata.json');snapshot=json.loads(meta.read_bytes())
    assert snapshot['schema_version']==2 and snapshot['mode']=='closed_snapshot'
    byroot={d['root']:d for d in snapshot['distributions']}
    assert set(byroot)=={'wheel-'+k for k,v in watched.items() if v is not None}
    count=0;sumbytes=0
    for name,files_ in wheel_files.items():
        if watched[name] is None:continue
        rec,=[k for k in files_ if k.endswith('.dist-info/RECORD') and k.count('/')==1]
        prefix=rec.rsplit('/',1)[0]+'/'
        expected={k.removeprefix(prefix):(len(b),H(b)) for k,b in files_.items() if k.startswith(prefix)}
        actual=byroot['wheel-'+name]
        assert actual['entry_point_groups']==watched[name] and actual['path']==prefix.rstrip('/') and not actual['shadowed']
        actual_files={f['path']:(f['size'],f['sha256']) for f in actual['files']}
        assert expected==actual_files
        count+=len(expected);sumbytes+=sum(n for n,h in expected.values())
    manifest,=dist.rglob('ryupy-artifact.json');mf=json.loads(manifest.read_bytes())
    actual_modules={x['name'] for x in mf['modules']}
    spath,=out.rglob('wheel-verified-sources.json')
    proof=json.loads(spath.read_bytes());assert proof['schema_version']==1 and proof['phase']=='hard_graph_verified'
    verified={x['module']:x for x in proof['sources']}
    assert len(verified)==len(proof['sources'])
    for mod,row in verified.items():
        top=mod.split('.')[0];raw=wheel_files[top][row['archive_path']]
        assert row['compiled_sha256']==H(raw) and mod in actual_modules
    for row in audit['wheels']:
        assert set(row['metadata_hard_modules'])<=set(verified)
    import tarfile
    with tarfile.open(root/'crates/ryupy-driver/catalog/cpython-sources.tar') as archive:
        embedded={f.name:archive.extractfile(f).read() for f in archive.getmembers() if f.isfile()}
    embedded['colorsys.py']=(root/'crates/ryupy-driver/catalog/cpython-3.12.13/colorsys.py').read_bytes()
    facts=json.loads((root/'crates/ryupy-driver/catalog/facts-v2.json').read_bytes())
    assert proof['catalog_version']==facts['catalog_version']
    catalog={row['module']:row for row in proof['catalog_sources']}
    assert len(catalog)==len(proof['catalog_sources'])
    for name,row in catalog.items():
        assert facts['modules'][name]['admission']!='detected_only' and row['compiled_sha256']==H(embedded[row['catalog_path']])
        if row['hard']:assert name in actual_modules
    required_stdlib={'html','html.parser','html.entities','_markupbase'}
    assert required_stdlib<=actual_modules and required_stdlib<=set(catalog)
    print('LOCKED_METADATA_REAL_SOURCE_PROOF',label,len(verified),'catalog',sorted(catalog),flush=True)
    published={a['relative_path'] for a in mf['artifacts'] if a['role']=='declared_resource'}
    assert len(published)==len(expected_resources)
    for name,bytes_ in expected_resources.items():
        target,=[p for p in published if p.endswith('/'+name)];assert (dist/target).read_bytes()==bytes_
    print('LOCKED_METADATA_AUDIT',label,count,sumbytes,len(published),snapshot['payload_sha256'],flush=True)
    save=case/label;save.mkdir();shutil.copytree(dist,save/'dir')
    solo=save/'solo';solo.mkdir();shutil.copy2(shell,solo/entry.stem);assert list(solo.iterdir())==[solo/entry.stem]
    return (out,dist,shell,save,cp_expected)
products={}
# 自有的未授权安装元数据不得被可信轮快照自动发现。
stray_metadata=src/'stray-1.0.dist-info';stray_metadata.mkdir()
(stray_metadata/'METADATA').write_text('Name: stray\nVersion: 1.0\n\n')
(stray_metadata/'entry_points.txt').write_text('[stray]\na = stray_local:x\n')
defaultout=src/'candidate-default'
default=invoke([cli,'--native','build',entry,'--onefile','-I',md,'-o',defaultout],cwd,env,900)
print('CANDIDATE_UNCHANGED_DEFAULT',receipt(default),flush=True);assert default.returncode==0
defaultsave=case/'default-solo';defaultsave.mkdir();shutil.copy2(defaultout/'app.onefile/app',defaultsave/'app')
products['markdown']=check_build('md-product',entry,{'schema_version':3,'wheels':[mdspec]},{'markdown':files},{'markdown':['markdown.extensions']},{},refs['3.12.13'])

combo=src/'combo.py'
combo.write_bytes(source.read_bytes()+b'\nfrom certifi import contents, where\np=where()\nwith open(p,"rb") as f:\n    data=f.read()\ntext=contents()\nprint(p==where(),data==text.encode("ascii"),len(data),text.count("-----BEGIN CERTIFICATE-----"))\n')
combo_refs={ver:invoke([p,'-SB',combo],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,[md,cert,*(deps if ver=='3.9.25' else [])]))),90) for ver,p in cpbins.items()}
print('COMBINATION_ORIGINAL_CP',{v:receipt(r) for v,r in combo_refs.items()},flush=True);assert eq(*combo_refs.values()) and all(r.returncode==0 and not r.stderr for r in combo_refs.values())
request.write_text(json.dumps({'schema_version':1,'mode':'closed_snapshot','roots':[{'id':'locked-original','path':str(md)},{'id':'locked-certifi','path':str(cert)}]}))
combojit=invoke([cli,'--native','run',combo,'-I',md,'-I',cert,'--distribution-metadata',request,*[a for t in targets for a in ('--include-module',t)]],cwd,env,180)
print('COMBINATION_EXISTING_EXPLICIT_JIT',eq(combojit,combo_refs['3.12.13']),receipt(combojit),flush=True);assert eq(combojit,combo_refs['3.12.13'])
resources={p:b for p,b in cf.items() if p.startswith('certifi/') and not p.lower().endswith(('.py','.pyi'))}
assert len(resources)==2
cfg={'schema_version':3,'wheels':[mdspec,certspec]}
products['combination']=check_build('combo-product',combo,cfg,{'markdown':files,'certifi':cf},{'markdown':['markdown.extensions'],'certifi':[]},resources,combo_refs['3.12.13'])
resource_only=dict(certspec);del resource_only['metadata']
products['combination-resource-only']=check_build('combo-resource-only',combo,{'schema_version':3,'wheels':[mdspec,resource_only]},{'markdown':files,'certifi':cf},{'markdown':['markdown.extensions'],'certifi':None},resources,combo_refs['3.12.13'])
out,dist,shell,save,_=products['combination'];before=(H(shell.read_bytes()),tree_sha(dist));private=set(out.rglob('ryupy-wheel-0'))
def negative(label,cfg,reason,early=True):
    lock.write_text(json.dumps(cfg));r=build(combo,lock,out)
    err=r.stderr.decode('utf-8','backslashreplace')
    assert r.returncode!=0 and reason in err and before==(H(shell.read_bytes()),tree_sha(dist)),(label,receipt(r))
    if early:assert set(out.rglob('ryupy-wheel-0'))==private
    print('LOCKED_METADATA_NEGATIVE',label,reason,'old unchanged',flush=True)

negative('unknown-group',{'schema_version':3,'wheels':[dict(mdspec,metadata={'entry_point_groups':['missing_group']}),certspec]},'入口组不存在')
negative('duplicate-group',{'schema_version':3,'wheels':[dict(mdspec,metadata={'entry_point_groups':['markdown.extensions','markdown.extensions']}),certspec]},'入口组重复')
negative('wrong-external-hash',{'schema_version':3,'wheels':[dict(mdspec,sha256='0'*64),certspec]},'摘要')
nometa=dict(mdspec);del nometa['metadata'];negative('missing-declaration',{'schema_version':3,'wheels':[nometa,certspec]},'声明数不符')

# 仅自有、无外部执行/副作用的最小真实 wheel，验证组授权和错误身份。
def fixture(name,top,entries,meta_name='Generic',module=True,metadata=True,metadata_bytes=None,extra_files=None):
    dist=meta_name+'-1.0.dist-info/'
    f={top+'/__init__.py':b'',dist+'WHEEL':b'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n'}
    if module:f[top+'/plugin.py']=b'def go():\n    return "ready"\n'
    if metadata:f[dist+'METADATA']=metadata_bytes if metadata_bytes is not None else ('Metadata-Version: 2.1\nName: '+meta_name+'\nVersion: 1.0\n\n').encode()
    if extra_files:f.update(extra_files)
    if entries is not None:f[dist+'entry_points.txt']=entries
    record=dist+'RECORD';lines=io.StringIO(newline='');writer=csv.writer(lines,lineterminator='\n')
    for p,b in sorted(f.items()):writer.writerow([p,'sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b'=').decode(),str(len(b))])
    writer.writerow([record,'','']);f[record]=lines.getvalue().encode()
    wheelpath=src/name
    with zipfile.ZipFile(wheelpath,'x') as z:
        for p,b in sorted(f.items()):
            info=zipfile.ZipInfo(p);info.create_system=3;info.external_attr=0o100644<<16
            z.writestr(info,b)
    return {'wheel':name,'sha256':H(wheelpath.read_bytes()),'top_level':top,'packages':[],'metadata':{'entry_point_groups':['chosen']}},f
picked=b'[chosen]\na = generic.plugin:go\n[unselected]\nb = generic.plugin:go\n'
g,gfiles=fixture('generic-1.0-py3-none-any.whl','generic',picked,extra_files={'generic/hidden.py':b'owned=True\n'})
bad,_=fixture('fake-1.0-py3-none-any.whl','fake',b'[chosen]\na = fake.missing:go\n',meta_name='Fake')
negative('false-target',{'schema_version':3,'wheels':[mdspec,certspec,bad]},'入口目标缺失')
badmeta,_=fixture('no_meta-1.0-py3-none-any.whl','absent',b'[chosen]\na = absent.plugin:go\n',meta_name='Absent',metadata=False)
negative('missing-METADATA',{'schema_version':3,'wheels':[mdspec,certspec,badmeta]},'METADATA 缺失')
dup,_=fixture('dupe-1.0-py3-none-any.whl','dupe',b'[chosen]\na = dupe.plugin:go\n',meta_name='Generic')
negative('duplicate-distribution',{'schema_version':3,'wheels':[mdspec,certspec,g,dup]},'分发身份重复')
# 加严合同的实际早期失败；每轮内容仍经真实ZIP/RECORD/外部SHA审计。
folded,_=fixture('folded-1.0-py3-none-any.whl','folded',b'[chosen]\na = folded.plugin:go\n',meta_name='Folded',metadata_bytes=b'Metadata-Version: 2.1\nName: Folded\n folded continuation\nVersion: 1.0\n\n')
negative('folded-identity',{'schema_version':3,'wheels':[mdspec,certspec,folded]},'身份字段不能折行')
mis,_=fixture('mismatch-1.0-py3-none-any.whl','mismatch',b'[chosen]\na = mismatch.plugin:go\n',meta_name='Mismatch',metadata_bytes=b'Metadata-Version: 2.1\nName: Other\nVersion: 1.0\n\n')
negative('different-distribution-name',{'schema_version':3,'wheels':[mdspec,certspec,mis]},'分发根与METADATA身份不一致')
large,_=fixture('large-1.0-py3-none-any.whl','large',b'[chosen]\na = large.plugin:go\n#'+b'x'*(1024*1024)+b'\n',meta_name='Large')
negative('metadata-budget-before-parse',{'schema_version':3,'wheels':[mdspec,certspec,large]},'完整分发快照超过2048文件或1MiB')
resource_dup,_=fixture('resdup-1.0-py3-none-any.whl','resdup',None,meta_name='Generic',extra_files={'resdup/data.txt':b'owned'})
del resource_dup['metadata'];resource_dup['packages']=[{'anchor':'resdup','roots':['.']}]
negative('duplicate-unselected-distribution',{'schema_version':3,'wheels':[mdspec,certspec,g,resource_dup]},'分发身份重复')
def many(top):
    extra={top+'/m'+str(i)+'.py':b'def go():\n    return 1\n' for i in range(130)}
    ep=('[chosen]\n'+''.join('m'+str(i)+' = '+top+'.m'+str(i)+':go\n' for i in range(130))).encode()
    return fixture(top+'-1.0-py3-none-any.whl',top,ep,meta_name=top,extra_files=extra)[0]
negative('aggregate-hard-module-limit',{'schema_version':3,'wheels':[mdspec,certspec,many('smallone'),many('smalltwo')]},'聚合元数据硬模块数超限')
shadow=src/'markdown.py';shadow.write_text('marker = "shadow"\n')
negative('module-instead-of-parent',cfg,'父包未找到或不是普通包',False);shadow.unlink()
shutil.copytree(md/'markdown',src/'markdown')
negative('same-byte-complete-package-shadow',cfg,'遮蔽',False);shutil.rmtree(src/'markdown')
# 实际组授权：两组的target是同一已硬编译模块；未选组仍可读原名称/值，却不能.load。
scope=src/'groups.py'
(src/'stray_local.py').write_text('owned=True\n')
scope.write_text("from importlib.metadata import entry_points\nfrom generic.plugin import go\nfrom importlib.util import find_spec\nspec=find_spec(\"colorsys\")\nfrom colorsys import rgb_to_hsv\na=entry_points(group=\"chosen\")[\"a\"]\nb=entry_points(group=\"unselected\")[\"b\"]\nprint(a.name,a.group,a.value,a.load()())\nprint(b.name,b.group,b.value,go())\ntry:\n    b.load()\n    print(\"loaded\")\nexcept NotImplementedError:\n    print(\"blocked\")\nprint(\"catalog\",spec.name,rgb_to_hsv(1.0,0.0,0.0))\ntry:\n    found=find_spec(\"sys\")\n    print(\"legacy-sys\",found.name if found is not None else \"None\")\nexcept (NotImplementedError,ValueError) as error:\n    print(\"legacy-sys\",type(error).__name__)\ntry:\n    found=find_spec(\"generic.hidden\")\n    print(\"hidden\",found.name if found is not None else \"None\")\nexcept NotImplementedError as error:\n    print(\"hidden\",type(error).__name__)\ntry:\n    found=find_spec(\"queue\")\n    print(\"detected-only\",found.name if found is not None else \"None\")\nexcept NotImplementedError as error:\n    print(\"detected-only\",type(error).__name__)\ntry:\n    found=find_spec(\"stray_local\")\n    print(\"stray\",found.name if found is not None else \"None\")\nexcept NotImplementedError as error:\n    print(\"stray\",type(error).__name__)\n")
lock.write_text(json.dumps({'schema_version':3,'wheels':[g]}));genericout=src/'generic-out';r=build(scope,lock,genericout)
print('GROUP_AUTHORITY_PRODUCT',receipt(r),flush=True);assert r.returncode==0
# CP3.12 原生API对照说明 intentional boundary：CP没有显式轮选组授权，返回loaded；产品期望只差该行。
cp=invoke([cpbins['3.12.13'],'-SB',scope],cwd,dict(clean,PYTHONPATH=str(src/g['wheel'])),90)
assert cp.returncode==0 and not cp.stderr and b'loaded\n' in cp.stdout and b'catalog colorsys (0.0, 1.0, 1.0)\n' in cp.stdout
assert b'legacy-sys sys\n' in cp.stdout and b'hidden generic.hidden\n' in cp.stdout and b'detected-only queue\n' in cp.stdout and b'stray stray_local\n' in cp.stdout
print('GROUP_AUTHORITY_CP312',receipt(cp),flush=True)
gexpected=cp.stdout.replace(b'loaded\n',b'blocked\n').replace(b'legacy-sys sys\n',b'legacy-sys NotImplementedError\n').replace(b'hidden generic.hidden\n',b'hidden NotImplementedError\n').replace(b'detected-only queue\n',b'detected-only NotImplementedError\n').replace(b'stray stray_local\n',b'stray NotImplementedError\n')
gproof,=genericout.rglob('wheel-verified-sources.json')
greport=json.loads(gproof.read_bytes());gcat={r['module']:r for r in greport['catalog_sources']}
gmanifest,=(genericout/'groups.dist').rglob('ryupy-artifact.json')
gactual={r['name'] for r in json.loads(gmanifest.read_bytes())['modules']}
colorbytes=(root/'crates/ryupy-driver/catalog/cpython-3.12.13/colorsys.py').read_bytes()
assert 'colorsys' in gactual and gcat['colorsys']['compiled_sha256']==H(colorbytes)
assert not ({'sys','queue','generic.hidden','stray_local'} & set(gcat)) and not ({'generic.hidden','stray_local'} & gactual)
print('INDEPENDENT_CATALOG_PROOF',gcat,flush=True)
gsolo=case/'generic-solo';gsolo.mkdir();shutil.copy2(genericout/'groups.onefile/groups',gsolo/'groups')
# 同字节普通用户源不能伪造编译器token；普通父包阻断catalog子级补齐。
localcolor=src/'colorsys.py';localcolor.write_bytes(colorbytes)
localhtml=src/'html';localhtml.mkdir();(localhtml/'__init__.py').write_text('owned=True\n')
local_scope=src/'localgroups.py';local_scope.write_text(scope.read_text()+'''
import html
try:
    spec=find_spec("html.parser")
    print("parent",spec.name if spec is not None else "None")
except NotImplementedError:
    print("parent","NotImplementedError")
''')
lock.write_text(json.dumps({'schema_version':3,'wheels':[g]}));localout=src/'local-groups';r=build(local_scope,lock,localout)
print('LOCAL_CATALOG_CONFLICT_PRODUCT',receipt(r),flush=True);assert r.returncode==0
localproof,=localout.rglob('wheel-verified-sources.json')
localcat={x['module'] for x in json.loads(localproof.read_bytes())['catalog_sources']}
localmanifest,=(localout/'localgroups.dist').rglob('ryupy-artifact.json')
localactual={x['name'] for x in json.loads(localmanifest.read_bytes())['modules']}
assert 'colorsys' in localactual and 'html' in localactual and 'html.parser' not in localactual and not ({'colorsys','html','html.parser'} & localcat)
lc=invoke([cpbins['3.12.13'],'-SB',local_scope],cwd,dict(clean,PYTHONPATH=str(src/g['wheel'])),90)
assert lc.returncode==0 and not lc.stderr and lc.stdout==cp.stdout+b'parent None\n'
lexpected=gexpected+b'parent NotImplementedError\n'
lso=case/'local-solo';lso.mkdir();shutil.copy2(localout/'localgroups.onefile/localgroups',lso/'localgroups')
localcolor.unlink();shutil.rmtree(localhtml)

# 原真实Markdown console_scripts 保留可发现但未授权；不执行入口点。
scope2=src/'mdgroups.py';scope2.write_text('from importlib.metadata import entry_points\np=entry_points(group="console_scripts")["markdown_py"]\nprint(p.name,p.value,p.group)\ntry:\n    p.load()\n    print("loaded")\nexcept NotImplementedError:\n    print("blocked")\n')
lock.write_text(json.dumps({'schema_version':3,'wheels':[mdspec]}));mdgo=src/'mdgroupsout';r=build(scope2,lock,mdgo)
print('MARKDOWN_GROUP_AUTHORITY_PRODUCT',receipt(r),flush=True);assert r.returncode==0
cp=invoke([cpbins['3.12.13'],'-SB',scope2],cwd,dict(clean,PYTHONPATH=str(md)),90)
assert cp.returncode==0 and not cp.stderr and cp.stdout.endswith(b'loaded\n')
mdgexpected=cp.stdout.removesuffix(b'loaded\n')+b'blocked\n'
mdgsolo=case/'mdgroups-solo';mdgsolo.mkdir();shutil.copy2(mdgo/'mdgroups.onefile/mdgroups',mdgsolo/'mdgroups')
# schema 1 resource-only previously accepted: prove existing contract after schema3.
oldapp=src/'old.py';oldapp.write_text('from certifi import contents\nprint(len(contents()))\n')
oldcp=invoke([cpbins['3.12.13'],'-SB',oldapp],cwd,dict(clean,PYTHONPATH=str(cert)),90)
lock.write_text(json.dumps({'schema_version':1,'wheel':certspec['wheel'],'sha256':certspec['sha256'],'packages':certspec['packages']}))
oldout=src/'oldout';old=build(oldapp,lock,oldout);assert old.returncode==0,receipt(old)
oldsolo=case/'old-solo';oldsolo.mkdir();shutil.copy2(oldout/'old.onefile/old',oldsolo/'old')
# schema2 是相同真实单轮资源锁（另外已有全部三轮门）；两格式均保持既有部署。
lock.write_text(json.dumps({'schema_version':2,'wheels':[{'wheel':certspec['wheel'],'sha256':certspec['sha256'],'packages':certspec['packages']}]}))
oldout2=src/'oldout2';old=build(oldapp,lock,oldout2);assert old.returncode==0,receipt(old)
oldsolo2=case/'old-solo2';oldsolo2.mkdir();shutil.copy2(oldout2/'old.onefile/old',oldsolo2/'old')
# 真正搬走整个输入/构建树，然后在无 PATH 的干净 cwd 执行唯一 shell 和目录。
shutil.rmtree(src)
failures=[]
for label,(_,_,_,destination,cp) in products.items():
    name='app' if label=='markdown' else 'combo'
    for mode,p in [('directory',destination/'dir'/name),('onefile',destination/'solo'/name)]:
        r=invoke([p],cwd,clean,120)
        print('LOCKED_METADATA_RELOCATED',label,mode,receipt(r),flush=True)
        if not eq(r,cp):failures.append((label,mode,receipt(r)))
for p,expected in [(defaultsave/'app',refs['3.12.13'].stdout),(gsolo/'groups',gexpected),(lso/'localgroups',lexpected),(mdgsolo/'mdgroups',mdgexpected),(oldsolo/'old',oldcp.stdout),(oldsolo2/'old',oldcp.stdout)]:
    r=invoke([p],cwd,clean,120)
    print('LOCKED_METADATA_SCOPE_RELOCATED',p.parent.name,receipt(r),repr(r.stdout),flush=True)
    if not (r.returncode==0 and not r.stderr and r.stdout==expected):failures.append((p.parent.name,receipt(r),repr(expected)))
assert not failures,failures
