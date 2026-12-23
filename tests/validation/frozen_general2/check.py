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
def worker_env(home,allow_path):
    home.mkdir(exist_ok=True);td=home/'tmp';td.mkdir(exist_ok=True)
    e={'PATH':os.environ['PATH'] if allow_path else '','HOME':str(home),'TMPDIR':str(td),'TEMP':str(td),'TMP':str(td),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0'}
    if win:
        for k in ['COMSPEC','WINDIR','SystemRoot']:
            if k in os.environ:e[k]=os.environ[k]
        for key,leaf in [('APPDATA','roaming'),('LOCALAPPDATA','local'),('USERPROFILE','profile')]:
            fd=home/leaf;fd.mkdir(exist_ok=True);e[key]=str(fd)
    return e
def run_case(n,row):
    ident=row['id'];case=top/str(n);case.mkdir();src=case/'s';src.mkdir();cwd=case/'cwd';cwd.mkdir();entry,incs,srcproof=orig_sources(row,src)
    neutral=case/'neutral';neutral.mkdir()
    def receipt_files(run_dir):
        out={}
        for p in run_dir.rglob('*'):
            assert not p.is_symlink()
            if p.is_file():out[p.relative_to(run_dir).as_posix()]=p.read_bytes()
        return out
    refs={};reference_files={}
    for ver,p in cpbins.items():
        cp_dir=case/('cp-'+ver);cp_dir.mkdir();assert not list(cp_dir.iterdir())
        refs[ver]=invoke([p,'-SB',entry],cp_dir,dict(worker_env(neutral,False),PYTHONPATH=os.pathsep.join(incs)),90)
        reference_files[ver]=receipt_files(cp_dir)
    assert reference_files['3.9.25']==reference_files['3.12.13']
    print('PORTABLE_SIDE_EFFECT_ORACLE',ident,{k:{n:H(b) for n,b in files.items()} for k,files in reference_files.items()},flush=True)
    print('PORTABLE_ORACLES',json.dumps(dict(id=ident,**srcproof,refs={ver:receipt(res) for ver,res in refs.items()}),sort_keys=True),flush=True)
    assert all(r.returncode==0 and r.stdout for r in refs.values()),'untouched CP entrance failed'
    name=entry.stem+('.exe' if win else '');out=src/'o';assert not out.exists()
    args=[a for inc in incs for a in ('-I',str(inc))]
    build=invoke([cli,'--native','build',entry,'--onefile','-o',out,*args],cwd,env,900)
    if build.returncode:
        print('PORTABLE_BUILD_FRONTIER',ident,repr(build.stderr[-3000:]),flush=True);return False
    dist=out/(entry.stem+'.dist');inner=dist/name;shell=out/(entry.stem+'.onefile')/name
    assert shell.is_file() and not shell.is_symlink() and list(shell.parent.iterdir())==[shell]
    for path in [shell,inner]:image_header(path,rid)
    manifest,=dist.rglob('ryupy-artifact.json');mf=json.loads(manifest.read_bytes());ent,=[i for i in mf['artifacts'] if i['role']=='native_executable'];assert pathlib.PurePosixPath(ent['relative_path']).name==name
    rsp=[p for p in out.rglob('*.ilc.rsp') if (entry.stem+'.dll').encode() in p.read_bytes() and b'RyuPy.Runtime.dll' in p.read_bytes()];assert rsp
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
        run_dir=case/('run-'+mode);run_dir.mkdir();assert not list(run_dir.iterdir())
        result=invoke([exe],run_dir,clean,120);created=receipt_files(run_dir)
        match={ver:eq(result,ans) and created==reference_files[ver] for ver,ans in refs.items()}
        print('PORTABLE_SIDE_EFFECT',ident,mode,{n:H(b) for n,b in created.items()},flush=True)
        good=all(match.values()) and result.returncode==0
        print('PORTABLE_RESULT',json.dumps(dict(rid=rid,id=ident,mode=mode,exact_both=good,match=match,stdout_match={k:result.stdout==v.stdout for k,v in refs.items()},stderr_match={k:result.stderr==v.stderr for k,v in refs.items()},**receipt(result)),sort_keys=True),flush=True)
        exact=exact and good
    assert list(deliver.iterdir())==[target]
    return exact
results={}
for n,ident in enumerate(('binaryornot','termcolor')):
    row=next(r for r in rows if r['id']==ident)
    try:results[ident]=run_case(n,row)
    except Exception as error:
        import traceback;traceback.print_exc();print('PORTABLE_PREREQ',ident,repr(error),flush=True);results[ident]=False
print('PORTABLE_SUMMARY',rid,json.dumps(results,sort_keys=True),flush=True)
assert all(results.values()),results
