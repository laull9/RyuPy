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


case=top/'old-guards';case.mkdir();src=case/'s';src.mkdir();cwd=case/'cwd';cwd.mkdir();neutral=case/'neutral';neutral.mkdir()
clean=worker_env(neutral,False)
dist='Generic-1.0.dist-info/'
files={'generic/__init__.py':b'','generic/plugin.py':b'def go():\n    return "ready"\n','generic/hidden.py':b'owned=True\n',dist+'WHEEL':b'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n',dist+'METADATA':b'Metadata-Version: 2.1\nName: Generic\nVersion: 1.0\n\n',dist+'entry_points.txt':b'[chosen]\na = generic.plugin:go\n[unselected]\nb = generic.plugin:go\n'}
record=dist+'RECORD';rows=io.StringIO(newline='');writer=csv.writer(rows,lineterminator='\n')
for p,b in sorted(files.items()):writer.writerow([p,'sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b'=').decode(),str(len(b))])
writer.writerow([record,'','']);files[record]=rows.getvalue().encode()
validate_record(files,record)
wheelpath=src/'generic-1.0-py3-none-any.whl'
with zipfile.ZipFile(wheelpath,'x') as z:
    for p,b in sorted(files.items()):
        i=zipfile.ZipInfo(p);i.create_system=3;i.external_attr=0o100644<<16;z.writestr(i,b)
cfg={'schema_version':3,'wheels':[{'wheel':wheelpath.name,'sha256':H(wheelpath.read_bytes()),'top_level':'generic','packages':[],'metadata':{'entry_point_groups':['chosen']}}]}
lock=src/'lock.json';lock.write_text(json.dumps(cfg))
entry=src/'app.py';entry.write_text('from importlib.metadata import entry_points\nfrom generic.plugin import go\nfrom importlib.util import find_spec\na=entry_points(group="chosen")["a"]\nb=entry_points(group="unselected")["b"]\nprint(a.name,a.group,a.value,a.load()())\nprint(b.name,b.group,b.value,go())\ntry:\n    b.load()\n    print("loaded")\nexcept NotImplementedError:\n    print("blocked")\nfor name,label in [("sys","legacy-sys"),("generic.hidden","hidden"),("queue","detected-only")]:\n    try:\n        found=find_spec(name)\n        print(label,found.name if found is not None else "None")\n    except (NotImplementedError,ValueError) as error:\n        print(label,type(error).__name__)\n')
ref=invoke([cpbins['3.12.13'],'-SB',entry],cwd,dict(clean,PYTHONPATH=str(wheelpath)),90)
assert ref.returncode==0 and not ref.stderr
print('OLD_AUTHORITY_CP312',receipt(ref),repr(ref.stdout),flush=True)
out=src/'o';b=invoke([cli,'--native','build',entry,'--onefile','--wheel-resources',lock,'-o',out],cwd,env,900)
assert b.returncode==0,receipt(b)
shell=out/'app.onefile/app';image_header(shell,rid)
m,=(out/'app.dist').rglob('ryupy-artifact.json')
actual={x['name'] for x in json.loads(m.read_bytes())['modules']}
assert 'generic.plugin' in actual and 'generic.hidden' not in actual and 'queue' not in actual
solo=case/'solo';solo.mkdir();shutil.copy2(shell,solo/'app')
shutil.rmtree(src)
r=invoke([solo/'app'],cwd,clean,120)
print('OLD_AUTHORITY_RELOCATED',receipt(r),repr(r.stdout),flush=True)
expect=ref.stdout.replace(b'loaded\n',b'blocked\n').replace(b'legacy-sys sys\n',b'legacy-sys ValueError\n').replace(b'hidden generic.hidden\n',b'hidden NotImplementedError\n').replace(b'detected-only queue\n',b'detected-only NotImplementedError\n')
assert r.returncode==0 and not r.stderr and r.stdout==expect,(receipt(r),repr(expect))
