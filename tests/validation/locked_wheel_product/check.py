# 跨平台真实项目：固定 git 入口和锁定 sdist，两个独立 CP 与实际 ILC 产物逐字对比。
# 不屏蔽 SyntaxWarning，不以按行或换行归一化比较替代原始流；无包专用适配。
import hashlib,json,os,pathlib,platform,shutil,subprocess as sp,sys,base64,csv,io,re,stat,urllib.request,zipfile
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
from manifest_verify import image_header
win=False;rid='linux-x64';assert sys.platform=='linux' and platform.machine()=='x86_64'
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

entries={
 'certifi':b'from certifi import contents\ntext=contents()\nprint(len(text),text.count("-----BEGIN CERTIFICATE-----"),text.count("-----END CERTIFICATE-----"))\n',
 'tzdata':b'from importlib.resources import files\nimport tzdata\nb=files("tzdata.zoneinfo").joinpath("UTC").read_bytes()\nprint(len(b),b[:4],b[-7:])\n'}

anchors={'pyfiglet':'pyfiglet.fonts','certifi':'certifi','tzdata':'tzdata.zoneinfo'}
def exact_native(exe,rid):
    image_header(exe,rid)
def invoke_build(entry,lock,out,cwd,opts=[]):
    return invoke([cli,'--native','build',entry,'--onefile','--wheel-resources',lock,'-o',out,*opts],cwd,env,900)
def run_case(name):
    case=top/name;case.mkdir();src=case/'s';src.mkdir();cwd=case/'cwd';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();installed=src/'wheel'
    archive_files=wheel(name,installed)
    version,filename,hash=pins[name];archive=src/filename
    entry=src/'app.py'
    if name=='pyfiglet':
        rel='tests/projects/entries/pyfiglet_sample.py';raw=sp.check_output(['git','show','HEAD:'+rel],cwd=root);assert raw==(root/rel).read_bytes()
    else:raw=entries[name]
    entry.write_bytes(raw)
    clean=worker_env(neutral,False)
    refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=str(installed)),90) for ver,p in cpbins.items()}
    print('LOCKED_WHEEL_CP',name,{v:receipt(r) for v,r in refs.items()},flush=True);assert all(r.returncode==0 and r.stdout and not r.stderr for r in refs.values()) and eq(*refs.values())
    jit=invoke([cli,'--native','run',entry,'-I',installed],cwd,env,120);assert all(eq(jit,r) for r in refs.values()),receipt(jit);print('LOCKED_WHEEL_JIT',name,receipt(jit),flush=True)
    lock=src/'lock.json';data={'schema_version':1,'wheel':filename,'sha256':hash,'packages':[{'anchor':anchors[name],'roots':['.']}]}
    lock.write_text(json.dumps(data))
    out=src/'out';build=invoke_build(entry,lock,out,cwd)
    print('LOCKED_WHEEL_BUILD',name,build.returncode,repr(build.stderr[-1600:]),flush=True);assert build.returncode==0
    exe='app';dist=out/'app.dist';inner=dist/exe;shell=out/'app.onefile'/exe
    for p in (inner,shell):exact_native(p,rid)
    manifest,=dist.rglob('ryupy-artifact.json');mf=json.loads(manifest.read_bytes())
    assert not any(x.name.lower().startswith(('libpython','ryupy.cpython')) or x.name=='cpython-provider.json' for x in dist.rglob('*'))
    assert not any(x.suffix in ('.py','.pyc','.pyd') for x in dist.rglob('*'))
    assert any(b'RyuPy.Runtime.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
    reports=list(out.rglob('wheel-resource-snapshot.json'));assert len(reports)==1
    report=json.loads(reports[0].read_bytes());assert report['wheel_sha256']==hash and report['source_authority']=='locked_archive_bytes'
    prefix=anchors[name].replace('.','/')+'/'
    expected={p:b for p,b in archive_files.items() if p.startswith(prefix) and not p.lower().endswith(('.py','.pyi'))}
    actual={x['relative_path']:x for x in mf['artifacts'] if x['role']=='declared_resource'}
    assert len(actual)==len(expected)>0
    for rel,b in expected.items():
        n,=[n for n in actual if n.endswith('/'+rel)];assert (dist/n).read_bytes()==b
    print('LOCKED_WHEEL_RESOURCES',name,len(actual),sum(len(b) for b in expected.values()),hash,flush=True)
    moved=case/'directory';shutil.copytree(dist,moved);alone=case/'alone';alone.mkdir();target=alone/exe;shutil.copy2(shell,target)
    assert shell.read_bytes()==target.read_bytes() and list(alone.iterdir())==[target]
    # Check that explicit trust failures preserve the already installed exact product; no external files are involved.
    previous=(H(shell.read_bytes()),H(inner.read_bytes()))
    badcases=[('badhash',dict(data,sha256='0'*64)),('empty-anchors',dict(data,packages=[])),('duplicate-root',dict(data,packages=[{'anchor':anchors[name],'roots':['.','.']}]))]
    if name=='certifi':
        # Local ordinary safe module with same package name should be seen as a source conflict,
        # never used instead of the locked archive and never read as the approved source.
        shadow=src/'certifi';shadow.mkdir();(shadow/'__init__.py').write_bytes(b'pass\n')
        lock.write_text(json.dumps(data));r=invoke_build(entry,lock,out,cwd)
        assert r.returncode!=0 and '遮蔽' in r.stderr.decode('utf-8','backslashreplace') and previous==(H(shell.read_bytes()),H(inner.read_bytes())),receipt(r)
        print('LOCKED_WHEEL_SHADOW_REJECTED',name,repr(r.stderr[-600:]),flush=True)
        shutil.rmtree(shadow)
        local_link=src/'ordinary-link.whl';local_link.symlink_to(archive)
        badcases.append(('symlink',dict(data,wheel=local_link.name)))
        ordinary_dir=src/'archive-dir';ordinary_dir.mkdir();shutil.copy2(archive,ordinary_dir/filename)
        local_dir_link=src/'directory-link';local_dir_link.symlink_to(ordinary_dir,target_is_directory=True)
        badcases.append(('parent-symlink',dict(data,wheel=local_dir_link.name+'/'+filename)))
        # Integrity/classification controls are all local, harmless bytes; no extraction of malformed inputs.
        for label in ['record-change','duplicate','extra-header']:
            archive_control=src/(label+'.whl')
            with zipfile.ZipFile(archive) as original, zipfile.ZipFile(archive_control,'w') as copy:
                for item in original.infolist():
                    content=original.read(item)
                    if item.filename=='certifi/cacert.pem' and label=='record-change':
                        content=b'ordinary changed test bytes\n'
                    if item.filename=='certifi/cacert.pem' and label=='extra-header':
                        item.extra=b'\xff\xff\x00\x00'
                    copy.writestr(item,content)
                if label=='duplicate':
                    copy.writestr('certifi/cacert.pem',b'harmless duplicate')
            badcases.append((label,dict(data,wheel=archive_control.name,sha256=H(archive_control.read_bytes()))))
        # Same-length corruption of a benign local header name, without any traversal path.
        body=archive.read_bytes();needle=b'certifi/cacert.pem'
        with zipfile.ZipFile(archive) as original:pos=original.getinfo(needle.decode()).header_offset+30
        assert body[pos:pos+len(needle)]==needle
        altered=body[:pos]+b'certifi/caxert.pem'+body[pos+len(needle):]
        path=src/'local-name-control.whl';path.write_bytes(altered)
        badcases.append(('local-name-control',dict(data,wheel=path.name,sha256=H(altered))))
    for label,spec in badcases:
        lock.write_text(json.dumps(spec));r=invoke_build(entry,lock,out,cwd)
        assert r.returncode!=0 and previous==(H(shell.read_bytes()),H(inner.read_bytes())),(label,receipt(r))
        print('LOCKED_WHEEL_NEGATIVE',name,label,repr(r.stderr[-500:]),flush=True)
    # No opt-in: original wheel still lacks a registered data anchor in default AOT. No implicit change.
    default=src/'default';without=invoke([cli,'--native','build',entry,'--onefile','-I',installed,'-o',default],cwd,env,900)
    assert without.returncode==0,repr(without.stderr[-2000:])
    default_one=case/'default-one';default_one.mkdir();default_exe=default_one/exe
    shutil.copy2(default/'app.onefile'/exe,default_exe)
    shutil.rmtree(src);assert not src.exists() and list(alone.iterdir())==[target] and not list(cwd.iterdir())
    d=invoke([default_exe],cwd,clean,120);assert d.returncode!=0 and d.stderr;print('LOCKED_WHEEL_DEFAULT_RED',name,receipt(d),flush=True)
    for kind,path in [('directory',moved/exe),('onefile',target)]:
        r=invoke([path],cwd,clean,120);match=all(eq(r,v) for v in refs.values());assert match,receipt(r)
        print('LOCKED_WHEEL_RELOCATED',name,kind,match,receipt(r),flush=True)
    assert list(alone.iterdir())==[target]
    required={'pyfiglet':'standard.flf','certifi':'cacert.pem','tzdata':'UTC'}[name]
    resource,=[n for n in actual if n.endswith('/'+prefix+required)]
    missing=case/'missing';shutil.copytree(moved,missing);(missing/resource).unlink()
    r=invoke([missing/exe],cwd,clean,120);assert r.returncode!=0 and r.stderr
    print('LOCKED_WHEEL_MISSING_PAYLOAD',name,receipt(r),flush=True)
for name in ('pyfiglet','certifi','tzdata'):run_case(name)
print('LOCKED_WHEEL_ALL',rid,'3/3',flush=True)
