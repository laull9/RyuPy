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
# stock a807 resource-only wheel schema cannot authorize metadata; preserve product result instead of presuming its failure mode
wheelcfg=src/'lock.json';_,filename,digest=pins['markdown'];wheelcfg.write_text(json.dumps({'schema_version':2,'wheels':[{'wheel':filename,'sha256':digest,'packages':[{'anchor':'markdown','roots':['.']}]}]}))
out=src/'locked'
locked=invoke([cli,'--native','build',entry,'--onefile','--wheel-resources',wheelcfg,'-o',out],cwd,env,900)
print('MARKDOWN_STOCK_WHEEL_BUILD',receipt(locked),flush=True)
defaultout=src/'default'
default=invoke([cli,'--native','build',entry,'--onefile','-I',md,'-o',defaultout],cwd,env,900)
print('MARKDOWN_DEFAULT_BUILD',receipt(default),flush=True)
for label,res,o in [('DEFAULT',default,defaultout),('STOCK_WHEEL',locked,out)]:
    if res.returncode:continue
    p=o/'app.onefile/app';assert p.is_file();image_header(p,rid)
    if sys.platform=='darwin':sp.run(['/usr/bin/codesign','--verify',p],check=True,capture_output=True)
    relocated=case/label;relocated.mkdir();dist=relocated/'dist';shutil.copytree(o/'app.dist',dist);shell=relocated/'app';shutil.copy2(p,shell)
    print('BASELINE_RELOCATED_COPY',label,H(shell.read_bytes()),flush=True)
# true source-free: remove the entire test-owned input/build roots prior actual execution
shutil.rmtree(src)
for label,res in [('DEFAULT',default),('STOCK_WHEEL',locked)]:
    if res.returncode:continue
    relocated=case/label
    for mode,p in [('dir',relocated/'dist/app'),('onefile',relocated/'app')]:
        run=invoke([p],cwd,clean,120)
        print('MARKDOWN_MOVED_BASELINE',label,mode,eq(run,refs['3.12.13']),receipt(run),flush=True)
