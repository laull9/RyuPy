# 跨平台真实项目：固定 git 入口和锁定 sdist，两个独立 CP 与实际 ILC 产物逐字对比。
# 不屏蔽 SyntaxWarning，不以按行或换行归一化比较替代原始流；无包专用适配。
import hashlib,json,os,pathlib,platform,shutil,subprocess as sp,sys
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
from manifest_verify import image_header
win=os.name=='nt';rid='win-x64' if win else 'osx-arm64';assert ((win and platform.machine().lower() in ('amd64','x86_64')) or (sys.platform=='darwin' and platform.machine()=='arm64'))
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
def orig_sources(row,src):
    locked=src/'l';(locked/'_dist').mkdir(parents=True)
    names=[(row['pypi'],row['version'])]+([] if row['deps']=='-' else [tuple(d.strip().split('==')) for d in row['deps'].split(',')])
    for name,ver in sorted(set(names)):
        file,digest,url=lock[name,ver];assert P(file).name==file and urlparse(url).hostname=='files.pythonhosted.org'
        arc=locked/'_dist'/file
        assert fetch_projects.download(url,arc)==digest
        fetch_projects.extract(arc,locked/(name+'-'+ver))
    audit_sources(root,locked,[row]);incs=source_dirs([row],locked)
    rel='tests/projects/'+row['entry'];entry=src/P(row['entry']).name
    raw=sp.check_output(['git','show','HEAD:'+rel],cwd=root);assert raw==(root/rel).read_bytes()
    entry.write_bytes(raw);assert entry.read_bytes()==raw
    total=sum(p.is_file() for p in locked.rglob('*'))
    py=sum(1 for p in locked.rglob('*.py') if p.is_file())
    return entry,incs,{'archive_count':len(names),'original_files':total,'original_py_files':py,'entry_sha':H(raw)}
def receipt(r):
    return dict(exit=r.returncode,stdout_B=len(r.stdout),stdout_sha=H(r.stdout),stderr_B=len(r.stderr),stderr_sha=H(r.stderr),stderr_tail=r.stderr.decode('utf-8','backslashreplace')[-850:])
def eq(r,v):return (r.returncode,r.stdout,r.stderr)==(v.returncode,v.stdout,v.stderr)
wheel_pins={
    'metadata':('Markdown','3.5.2','Markdown-3.5.2-py3-none-any.whl','d43323865d89fc0cb9b20c75fc8ad313af307cc087e84b657d9eec768eddeadd'),
    'backport':('importlib-metadata','8.7.0','importlib_metadata-8.7.0-py3-none-any.whl','e5dd1551894c77868a30651cef00984d50e1002d06942a7101d34870c5f02afd'),
    'zipp':('zipp','3.23.0','zipp-3.23.0-py3-none-any.whl','071652d6115ed432f5ce1d34c336c0adfd6a884660d1e9712a256d3d3bd4b14e')}
def cp39_marker_closure(src):
    import email,urllib.request,zipfile
    deps=[];requirements={}
    for role,(name,version,file,digest) in wheel_pins.items():
        with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/{version}/json',timeout=45) as response:data=json.load(response)
        asset,=[f for f in data['urls'] if f['filename']==file];assert urlparse(asset['url']).hostname=='files.pythonhosted.org' and asset['digests']['sha256']==digest and asset['size']<200000
        wheel=src/file;assert fetch_projects.download(asset['url'],wheel)==digest
        with zipfile.ZipFile(wheel) as archive:
            meta,=[p for p in archive.namelist() if p.endswith('.dist-info/METADATA')]
            headers=email.message_from_bytes(archive.read(meta))
            assert headers['Version']==version
            requirements[role]=[x for x in headers.get_all('Requires-Dist',[]) if 'extra ==' not in x and 'extra==' not in x]
        if role!='metadata':deps.append(str(wheel))
    normalized=lambda r:''.join(r.split()).replace("'",'"').lower()
    assert any(normalized(r)=='importlib-metadata>=4.4;python_version<"3.10"' for r in requirements['metadata']),requirements
    assert any(normalized(r)=='zipp>=3.20' for r in requirements['backport']) and not requirements['zipp'],requirements
    print('ORACLE_MARKER_CLOSURE',requirements,'only-stage',sys.platform,'CP3.9',flush=True)
    return deps
def worker_env(home,allow_path):
    home.mkdir(exist_ok=True);td=home/'tmp';td.mkdir(exist_ok=True)
    e={'PATH':os.environ['PATH'] if allow_path else '','HOME':str(home),'TMPDIR':str(td),'TEMP':str(td),'TMP':str(td),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0'}
    if win:
        for k in ['COMSPEC','WINDIR','SystemRoot']:
            if k in os.environ:e[k]=os.environ[k]
        for key,leaf in [('APPDATA','roaming'),('LOCALAPPDATA','local'),('USERPROFILE','profile')]:
            fd=home/leaf;fd.mkdir(exist_ok=True);e[key]=str(fd)
    return e
def run_case(n,row,recipe=None):
    ident=row['id'];case=top/str(n);case.mkdir();src=case/'s';src.mkdir();cwd=case/'cwd';cwd.mkdir();entry,incs,srcproof=(None,[],{}) if 'fixture' in row else orig_sources(row,src)
    if 'fixture' in row:
        fixture=root/row['fixture'];shutil.copytree(fixture,src/'inputs');entry=src/'inputs/entry.py';incs=[str(entry.parent)];srcproof={'fixture':row['fixture'],'entry_sha':H(entry.read_bytes())}
    extras=cp39_marker_closure(src) if row['id']=='markdown' else []
    neutral=case/'neutral';neutral.mkdir()
    refs={ver:invoke([p,'-SB',entry],cwd,dict(worker_env(neutral,False),PYTHONPATH=os.pathsep.join([*incs,*(extras if ver=='3.9.25' else [])])),90) for ver,p in cpbins.items()}
    print('PORTABLE_ORACLES',json.dumps(dict(id=ident,explicit=bool(recipe),**srcproof,refs={ver:receipt(res) for ver,res in refs.items()}),sort_keys=True),flush=True)
    assert all(r.returncode==0 and r.stdout for r in refs.values()),'untouched CP entrance failed'
    name=entry.stem+('.exe' if win else '');out=src/'o';assert not out.exists()
    args=[a for inc in incs for a in ('-I',str(inc))]
    opt=[]
    if recipe:
        cfg=root/recipe;spec=json.loads(cfg.read_bytes());assert spec['schema_version']==1 and spec['modules']
        for mod in spec['modules']:opt+=['--include-module',mod['module']]
        opt+=['--resources',str(cfg)]
    build=invoke([cli,'--native','build',entry,'--onefile','-o',out,*args,*opt],cwd,env,900)
    if build.returncode:
        print('PORTABLE_BUILD_FRONTIER',ident,repr(build.stderr[-3000:]),flush=True);return False
    dist=out/(entry.stem+'.dist');inner=dist/name;shell=out/(entry.stem+'.onefile')/name
    assert shell.is_file() and not shell.is_symlink() and list(shell.parent.iterdir())==[shell]
    for path in [shell,inner]:image_header(path,rid)
    manifest,=dist.rglob('ryupy-artifact.json');mf=json.loads(manifest.read_bytes());ent,=[i for i in mf['artifacts'] if i['role']=='native_executable'];assert pathlib.PurePosixPath(ent['relative_path']).name==name
    rsp=[p for p in out.rglob('*.ilc.rsp') if (entry.stem+'.dll').encode() in p.read_bytes() and b'RyuPy.Runtime.dll' in p.read_bytes()];assert rsp
    if recipe:
        expected=[x for row in spec['modules'] for x in row['files']]
        found=[x for x in mf['artifacts'] if x['role']=='declared_resource'];assert len(found)==len(expected)>0
        for rel in expected:assert any(r['relative_path'].endswith('/'+rel) for r in found)
    assert not any(p.name.lower().startswith(('libpython','ryupy.cpython')) or p.name=='cpython-provider.json' for p in dist.rglob('*'))
    pfiles=[p.relative_to(dist).as_posix() for p in dist.rglob('*') if p.suffix.lower() in ('.py','.pyc','.pyd')]
    deliver=case/'moved one';deliver.mkdir();target=deliver/name;shutil.copy2(shell,target);assert H(shell.read_bytes())==H(target.read_bytes())
    moved=case/'standalone';shutil.copytree(dist,moved);control=moved/name
    print('PORTABLE_IMAGE',ident,rid,H(target.read_bytes()),H(control.read_bytes()),'rsp',len(rsp),'embedded_source_suffixes',len(pfiles),pfiles[:6],flush=True)
    if not win:
        for exe in [target,control]:sp.run(['/usr/bin/codesign','--verify',exe],check=True,capture_output=True)
    shutil.rmtree(src);assert not src.exists() and list(deliver.iterdir())==[target] and not list(cwd.iterdir())
    tmp=case/'home';tmp.mkdir()
    clean=worker_env(neutral,False)
    exact=True
    for mode,exe in [('directory',control),('onefile',target)]:
        result=invoke([exe],cwd,clean,120);match={ver:eq(result,ans) for ver,ans in refs.items()}
        good=all(match.values()) and result.returncode==0
        print('PORTABLE_RESULT',json.dumps(dict(rid=rid,id=ident,explicit=bool(recipe),mode=mode,exact_both=good,match=match,stdout_match={k:result.stdout==v.stdout for k,v in refs.items()},stderr_match={k:result.stderr==v.stderr for k,v in refs.items()},**receipt(result)),sort_keys=True),flush=True)
        exact=exact and good
    assert list(deliver.iterdir())==[target]
    if recipe and exact:
        missing=case/'incomplete-dist';shutil.copytree(moved,missing);res=found[0]['relative_path'];asset=missing/res
        if not asset.is_file():
            located=[p for p in missing.rglob(P(res).name) if p.is_file()];assert len(located)==1;asset=located[0]
        asset.unlink();failrun=invoke([missing/name],cwd,clean,120);assert failrun.returncode!=0 and failrun.stderr
        print('EXPLICIT_MISSING_DATA',ident,rid,res,repr(failrun.stderr[-430:]),flush=True)
    return exact
def lexical_probe():
    case=top/'lex';case.mkdir();src=case/'s';src.mkdir();cwd=case/'cwd';cwd.mkdir();(cwd/'neutral.txt').write_bytes(b'ok\n')
    entry=src/'entry.py';entry.write_bytes((P(__file__).parent/'paths.py').read_bytes())
    neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
    refs={v:invoke([cp,'-SB',entry],cwd,clean,90) for v,cp in cpbins.items()}
    for v,r in refs.items():print('PATH_ORACLE',v,r.returncode,repr(r.stdout),repr(r.stderr),flush=True)
    assert eq(refs['3.9.25'],refs['3.12.13']) and refs['3.9.25'].returncode==0 and not refs['3.9.25'].stderr
    oracle=refs['3.9.25']
    r=invoke([cli,'--native','run',entry],cwd,env,180);print('PATH_JIT',r.returncode,repr(r.stdout),repr(r.stderr),flush=True);assert eq(r,oracle)
    out=src/'o';r=invoke([cli,'--native','build',entry,'--onefile','-o',out],cwd,env,800);assert r.returncode==0,r.stderr[-1500:]
    shell=out/'entry.onefile/entry.exe';image_header(shell,rid);dest=case/'only';dest.mkdir();moved=dest/'entry.exe';shutil.copy2(shell,moved);shutil.rmtree(src)
    assert not src.exists() and list(dest.iterdir())==[moved]
    x=invoke([moved],cwd,clean,90);print('PATH_ONEFILE',x.returncode,H(x.stdout),repr(x.stderr),flush=True);assert eq(x,oracle)
def junction_guard():
    # 自有临时目录内的普通文件与目录 junction；不请求提权，不接触外部或用户目录。
    case=top/'guard';case.mkdir();src=case/'s';shutil.copytree(root/'tests/fixtures/resource_discovery/native',src)
    plain=src/'owned_data';plain.mkdir();(plain/'same.txt').write_bytes(b'owned input control\n');link=src/'pkg/data/junction'
    cmd=[os.environ['COMSPEC'],'/d','/c','mklink','/J',str(link),str(plain)]
    made=invoke(cmd,case,env,30);assert made.returncode==0 and os.path.samefile(link,plain),made.stderr
    attrs=os.lstat(link).st_file_attributes;assert attrs & 1024
    cfg=case/'cfg.json';cfg.write_text(json.dumps({'schema_version':1,'modules':[{'module':'pkg.data','files':['junction/same.txt']}]}))
    out=case/'o';bad=invoke([cli,'--native','build',src/'entry.py','--onefile','-I',src,'--include-module','pkg.data','--resources',cfg,'-o',out],case,env,360)
    assert bad.returncode!=0 and bad.stderr and not (out/'entry.onefile/entry.exe').exists() and (plain/'same.txt').read_bytes()==b'owned input control\n',(bad.returncode,bad.stderr[-1500:])
    print('JUNCTION_DECLARATION_REJECTED',bad.returncode,bad.stderr.decode('utf-8','backslashreplace')[-900:],flush=True)
lexical_probe()
junction_guard()
allcases=[('pyfiglet',None,'pyfiglet-default'),('pyfiglet','tests/aot/pyfiglet_ci/pyfiglet-standard.resources.json','pyfiglet-explicit'),('generic','tests/fixtures/resource_discovery/native/resources.json','generic-explicit')]
results={}
for n,(name,recipe,label) in enumerate(allcases):
    row=next(r for r in rows if r['id']==name) if name!='generic' else {'id':name,'fixture':'tests/fixtures/resource_discovery/native'}
    try:results[label]=run_case(n,row,recipe)
    except Exception as error:
        import traceback;traceback.print_exc();print('PORTABLE_PREREQ',label,repr(error),flush=True);results[label]=False
print('PORTABLE_SUMMARY',rid,json.dumps(results,sort_keys=True),flush=True)
assert results['pyfiglet-explicit'] and results['generic-explicit'] and not results['pyfiglet-default'],results
