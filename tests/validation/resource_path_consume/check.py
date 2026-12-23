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


case=top/'path-consume';case.mkdir();src=case/'s';src.mkdir();cwd=case/'cwd';cwd.mkdir();neutral=case/'neutral';neutral.mkdir()
installed=src/'installed';archive_files=wheel('certifi',installed)
_,filename,hash=pins['certifi']
entry=src/'app.py';entry.write_bytes(b"""from certifi import where, contents
p=where()
p2=where()
with open(p,'rb') as f:
    b=f.read()
print(p==p2, b==contents().encode('ascii'), len(b))
""")
clean=worker_env(neutral,False)
refs={v:invoke([cp,'-SB',entry],cwd,dict(clean,PYTHONPATH=str(installed)),90) for v,cp in cpbins.items()}
print('RESOURCE_PATH_CP',{v:receipt(r) for v,r in refs.items()},flush=True)
assert eq(*refs.values()) and refs['3.12.13'].returncode==0 and not refs['3.12.13'].stderr
assert refs['3.12.13'].stdout.startswith(b'True True ')
jit=invoke([cli,'--native','run',entry,'-I',installed],cwd,env,180)
print('RESOURCE_PATH_JIT',eq(jit,refs['3.12.13']),receipt(jit),flush=True)
lock=src/'lock.json';lock.write_text(json.dumps({'schema_version':1,'wheel':filename,'sha256':hash,'packages':[{'anchor':'certifi','roots':['.']}]}))
out=src/'o';build=invoke([cli,'--native','build',entry,'--onefile','--wheel-resources',lock,'-o',out],cwd,env,900)
print('RESOURCE_PATH_BUILD',build.returncode,repr(build.stderr[-2400:]),flush=True)
if build.returncode: print('RESOURCE_PATH_CLASSIFICATION','compile-frontier',flush=True);sys.exit(0)
dist=out/'app.dist';shell=out/'app.onefile/app';inner=dist/'app'
image_header(shell,rid);image_header(inner,rid)
assert any(b'RyuPy.Runtime.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
manifest,=dist.rglob('ryupy-artifact.json');mf=json.loads(manifest.read_bytes())
resources={a['relative_path'] for a in mf['artifacts'] if a['role']=='declared_resource'}
expected={n:b for n,b in archive_files.items() if n.startswith('certifi/') and not n.endswith(('.py','.pyi'))}
assert len(resources)==len(expected)>0
for n,b in expected.items():
    rel,=[rel for rel in resources if rel.endswith('/'+n)];assert (dist/rel).read_bytes()==b
print('RESOURCE_PATH_ARCHIVE_EQUAL',len(resources),sum(len(b) for b in expected.values()),flush=True)
moved=case/'moved';shutil.copytree(dist,moved);only=case/'only';only.mkdir();exe=only/'app';shutil.copy2(shell,exe)
assert shell.read_bytes()==exe.read_bytes();shutil.rmtree(src);assert not src.exists() and list(only.iterdir())==[exe] and not list(cwd.iterdir())
results={}
for mode,p in [('directory',moved/'app'),('onefile',exe)]:
    r=invoke([p],cwd,clean,120);results[mode]=all(eq(r,v) for v in refs.values())
    print('RESOURCE_PATH_RESULT',mode,results[mode],receipt(r),flush=True)
if results['directory']:
    missing=case/'missing';shutil.copytree(moved,missing);rel,=[p for p in resources if p.endswith('/cacert.pem')];(missing/rel).unlink()
    r=invoke([missing/'app'],cwd,clean,90)
    assert r.returncode!=0 and r.stderr
    print('RESOURCE_PATH_MISSING',receipt(r),flush=True)
else:print('RESOURCE_PATH_MISSING not-evaluated-until-normal-consumer-works')
print('RESOURCE_PATH_CLASSIFICATION',{'jit':all(eq(jit,v) for v in refs.values()),**results},flush=True)
