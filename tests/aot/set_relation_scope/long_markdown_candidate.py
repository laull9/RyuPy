"""保持E828真实长文、锁定原Markdown wheel和同一公开入口；只衡量实际正确性，不做性能计量。"""
import hashlib,json,os,pathlib,platform,shutil,subprocess as sp,sys,base64,csv,io,re,stat,urllib.request,zipfile
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
import fetch_projects
from manifest_verify import image_header
win=False;rid='linux-x64';assert sys.platform=='linux' and platform.machine()=='x86_64'
cli,cp39,data,top=map(lambda p:P(p).resolve(),sys.argv[1:5]);mode=sys.argv[5];assert mode=="new"
top.mkdir()
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
cpbins={'3.12.13':sys.executable,'3.9.25':cp39}
H=lambda b:hashlib.sha256(b).hexdigest()
def invoke(cmd,cwd,e,limit):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
for ver,path in cpbins.items():
    r=invoke([path,'-IS','-c','import platform; print(platform.python_version())'],top,env,30)
    assert (r.returncode,r.stdout.strip().decode(),r.stderr)==(0,ver,b'')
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

docs=data.read_bytes()
assert len(docs)==156623 and H(docs)=="ef123af76721e3d1b9abf744238c9ad3f714be7705f8854d66063cf67859daee"
entrytext=b'import markdown\nwith open("TODO.md",encoding="utf-8") as f:\n    text=f.read()\nprint(markdown.markdown(text,extensions=["extra"]))\n'
case=top/'markdown-doc';case.mkdir();src=case/'src';src.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
md=src/'markdown-installed';wheel('markdown',md);incs=[md];cp_extra=[]
for n in ('importlib-metadata','zipp'):
    p=src/('cp39-'+n);wheel(n,p);cp_extra.append(p)
(cwd/'TODO.md').write_bytes(docs)
entry=src/'entry.py';entry.write_bytes(entrytext)
refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,[*incs,*(cp_extra if ver=='3.9.25' else [])]))),180) for ver,p in cpbins.items()}
print('REAL_CP', {v:receipt(r) for v,r in refs.items()},flush=True)
assert eq(*refs.values()) and all(r.returncode==0 and len(r.stdout)==174257 and H(r.stdout)=="1a83188912a49590e7b28a151023ad265fbec33007a9f1d3d4413826bf55e03b" and not r.stderr for r in refs.values())
oracle=(0,refs['3.12.13'].stdout,b'')
incargs=[a for inc in incs for a in ('-I',inc)]
targets={}
for arm in ('jit','aot'):
    out=src/arm;args=[cli,'--native','build',entry,'-o',out,*incargs]
    if arm=='aot':args+=['--aot']
    built=invoke(args,src,env,900);print('REAL_BUILD',arm,receipt(built),flush=True);assert built.returncode==0,receipt(built)
    dist=out/'entry.dist' if arm=='aot' else out;exe=dist/'entry'
    assert exe.is_file();image_header(exe,rid)
    assert not any(p.name=='cpython-provider.json' or p.name.lower().startswith(('libpython','ryupy.cpython')) for p in dist.rglob('*'))
    if arm=='aot':
        assert not any(p.suffix in ('.py','.pyc','.pyd') for p in dist.rglob('*'))
        assert any(b'RyuPy.Runtime.dll' in p.read_bytes() and b'entry.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
    move=case/('moved-'+arm);shutil.copytree(dist,move);targets[arm]=move/'entry'
shutil.rmtree(src);assert not src.exists()
for arm,target in targets.items():
    e=dict(clean)
    if arm=='jit':e['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
    r=invoke([target],cwd,e,180);print('REAL_RELOCATED',arm,receipt(r),flush=True)
    (top/(arm+'.stderr')).write_bytes(r.stderr)
    (top/(arm+'.stdout')).write_bytes(r.stdout)
    targets[arm]=(r.returncode,r.stdout,r.stderr)==oracle
if all(targets.values()):
    print("LOCKED_UNMODIFIED_LONG_MARKDOWN_ACTUAL_DUAL_CP_AND_RELOCATED_JIT_NATIVE_AOT_PASS_NO_PERF",flush=True)
else:
    print("LOCKED_LONG_MARKDOWN_NEXT_DIAGNOSTIC_NO_PACKAGE_PASS",targets,flush=True)
