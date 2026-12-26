"""原官方 Flaskr 业务只读输入闭包；CPython 仅 oracle，不安装、构建或改写上游。"""
import base64,csv,email.parser,hashlib,io,json,os,pathlib,re,shutil,stat,subprocess as sp,sys,tarfile,urllib.request,zipfile
from urllib.parse import urlparse
P=pathlib.Path
root=P.cwd().resolve()
work=P(os.environ['WORKROOT']).resolve()
proof=work/'receipts';proof.mkdir()
inputs=work/'inputs';inputs.mkdir()
archives=inputs/'archives';archives.mkdir()
unpack=inputs/'unpacked';unpack.mkdir()
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):return H(p.read_bytes())
def require(x,msg):assert x,msg
def dump(n,obj):(proof/(n+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
def safe_name(n):
    p=pathlib.PurePosixPath(n)
    require(n and not p.is_absolute() and p.as_posix()==n and all(x not in ('','.','..') for x in n.split('/')) and '\\' not in n and ':' not in n,n)
    return p
def records(s):
    rows={}
    for row in csv.reader(io.StringIO(s,newline='')):
        require(len(row)==3 and row[0] not in rows,row)
        safe_name(row[0]);rows[row[0]]=tuple(row[1:])
    return rows
def record_hash(b):return 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b'=').decode()
pins=[
 ('Flask','3.1.3','flask-3.1.3-py3-none-any.whl','f4bcbefc124291925f1a26446da31a5178f9483862233b23c0c96a20701f670c','BSD-3-Clause'),
 ('Flask','3.1.3','flask-3.1.3.tar.gz','0ef0e52b8a9cd932855379197dd8f94047b359ca0a78695144304cb45f87c9eb','BSD-3-Clause'),
 ('blinker','1.9.0','blinker-1.9.0-py3-none-any.whl','ba0efaa9080b619ff2f3459d1d500c57bddea4a6b424b60a91141db6fd2f08bc','MIT'),
 ('click','8.1.8','click-8.1.8-py3-none-any.whl','63c132bbbed01578a06712a2d1f497bb62d9c1c0d329b7903a866228027263b2','BSD-3-Clause'),
 ('itsdangerous','2.2.0','itsdangerous-2.2.0-py3-none-any.whl','c6242fc49e35958c8b15141343aa660db5fc54d4f13a1db01a3f5891b98700ef','BSD-3-Clause'),
 ('Jinja2','3.1.6','jinja2-3.1.6-py3-none-any.whl','85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67','BSD-3-Clause'),
 ('Werkzeug','3.1.9','werkzeug-3.1.9-py3-none-any.whl','6392e50c78460ba618e5b21f08a71f59c99ce99cdc6cf6e3dd7e6ccca8754fab','BSD-3-Clause'),
 ('MarkupSafe','3.0.4','markupsafe-3.0.4.tar.gz','2e9ad7dd851bf45fab9f75cbff4cb493fee9979e8d8c7c9c3ee119022518edd6','BSD-3-Clause'),
 ('importlib_metadata','8.7.0','importlib_metadata-8.7.0-py3-none-any.whl','e5dd1551894c77868a30651cef00984d50e1002d06942a7101d34870c5f02afd','Apache-2.0'),
 ('zipp','3.23.1','zipp-3.23.1-py3-none-any.whl','0b3596c50a5c700c9cb40ba8d86d9f2cc4807e9bedb06bcdf7fac85633e444dc','MIT'),
]
def fetch(url,host,cap):
    require(urlparse(url).hostname==host and urlparse(url).scheme=='https',url)
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RyuPy immutable upstream Flaskr diagnostic'}),timeout=60) as r:
        require(urlparse(r.geturl()).hostname==host,r.geturl())
        b=r.read(cap+1)
    require(len(b)<=cap,url);return b
def extract(raw,filename,folder):
    data={}
    def put(n,b):
        safe_name(n);require(n not in data and len(b)<=8*1024*1024,n)
        data[n]=b
    if filename.endswith('.whl'):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for i in z.infolist():
                if i.is_dir():continue
                require(not stat.S_ISLNK(i.external_attr>>16) and i.file_size<=8*1024*1024,i.filename)
                put(i.filename,z.read(i))
        record,=[n for n in data if n.endswith('.dist-info/RECORD')]
        rows=records(data[record].decode('utf8'))
        require(set(rows)==set(data) and rows[record]==('',''),record)
        for n,b in data.items():
            if n!=record:require(rows[n]==(record_hash(b),str(len(b))),n)
        metadata=record.rsplit('/',1)[0]+'/METADATA'
        wheel=record.rsplit('/',1)[0]+'/WHEEL'
        require('Root-Is-Purelib: true' in data[wheel].decode() and 'Tag: py3-none-any' in data[wheel].decode(),wheel)
        require(not any(n.split('/')[0].endswith('.data') for n in data),filename)
    else:
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as z:
            for i in z:
                if i.isdir():continue
                require(i.isfile() and i.size<=8*1024*1024,i.name)
                put(i.name,z.extractfile(i).read())
        directory,=set(n.split('/')[0] for n in data)
        metadata=directory+'/PKG-INFO';record=None
    require(len(data)<=20000 and sum(map(len,data.values()))<=50*1024*1024,filename)
    folder.mkdir()
    for n,b in data.items():
        p=folder/n;p.parent.mkdir(exist_ok=True,parents=True)
        p.write_bytes(b)
    require({p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}=={n:H(b) for n,b in data.items()},filename)
    return data,metadata,record
def licenses(data,kind):
    found={}
    for n,b in data.items():
        # Keep all original LICENSE, COPYING, NOTICE files. Rights are verified on actual bytes.
        if re.match(r'^(license|licence|copying|notice)(?:[._-]|$)',P(n).name,re.I):
            t=b.decode('utf8');require(t.strip() and len(b)>40,n)
            found[n]={'sha256':H(b),'size':len(b),'text':t}
    require(bool(found),kind)
    texts=' '.join('\n'.join(v['text'] for v in found.values()).lower().split())
    if kind=='BSD-3-Clause':
        require('redistribution and use in source and binary forms' in texts and 'neither the name' in texts,'BSD license')
    elif kind=='MIT':
        require('permission is hereby granted' in texts and 'without warranty' in texts,'MIT license')
    elif kind=='Apache-2.0':
        require('apache license' in texts and 'version 2.0' in texts,'Apache license')
    return found
all_receipts={};roots={};all_data={}
for name,version,filename,expected,kind in pins:
    url=f'https://pypi.org/pypi/{name}/{version}/json'
    release=json.loads(fetch(url,'pypi.org',4*1024*1024))
    require(release['info']['version']==version,name)
    entry,=[v for v in release['urls'] if v['filename']==filename]
    require(entry['digests']['sha256']==expected and not entry['yanked'],filename)
    raw=fetch(entry['url'],'files.pythonhosted.org',8*1024*1024)
    require(H(raw)==expected and len(raw)==entry['size'],filename)
    (archives/filename).write_bytes(raw)
    folder=unpack/filename
    data,metadata,record=extract(raw,filename,folder)
    msg=email.parser.BytesParser().parsebytes(data[metadata])
    require(msg['Version']==version and msg['Name'].lower().replace('-','_')==name.lower().replace('-','_'),metadata)
    require(msg['Requires-Python']==release['info']['requires_python'],metadata)
    lic=licenses(data,kind)
    # Check every archive License-File declaration with exact path or unique legacy basename.
    for declared in msg.get_all('License-File',[]):
        safe_name(declared)
        candidates=[n for n in lic if n.endswith('/'+declared) or P(n).name==P(declared).name]
        require(len(candidates)==1 or (name=='Flask' and filename.endswith('.tar.gz') and (folder/metadata).parent.joinpath(declared).is_file()),(filename,declared,candidates))
    rec={'archive':filename,'url':entry['url'],'sha256':expected,'size':len(raw),'metadata':metadata,'metadata_sha256':H(data[metadata]),'requires_python':msg['Requires-Python'],'requires_dist':msg.get_all('Requires-Dist',[]),'license':kind,'license_files':lic,'record':record,'record_sha256':None if record is None else H(data[record]),'inventory':{n:{'sha256':H(b),'size':len(b)} for n,b in data.items()}}
    all_receipts[filename]=rec;all_data[filename]=data
    if filename.endswith('.whl'):roots[name]=str(folder)
    else:
        directory=P(metadata).parts[0];roots[name+'-sdist']=str(folder/directory)
    print('FLASK_ORIGINAL_ARCHIVE',filename,'files',len(data),'sha',expected,'license',list(lic),'requires',msg['Requires-Python'],msg.get_all('Requires-Dist',[]),flush=True)
    dump('archives',all_receipts)
# Verify runtime dependency edges against the exact Linux Python versions, excluding only declared extras.
# This independent checker accepts only the small concrete marker/specifier vocabulary of the pinned releases.
def version_tuple(v):return tuple(map(int,v.split('.')))
def normalize_name(s):return re.sub(r'[-_.]+','_',s.lower())
versions={normalize_name(n):v for n,v,*_ in pins}
def spec_ok(v,spec):
    if not spec.strip():return True
    a=version_tuple(v)
    for part in spec.replace('(','').replace(')','').split(','):
        match=re.fullmatch(r'\s*(>=|<=|==|>|<|!=)\s*(\d+(?:\.\d+)*)\s*',part)
        require(match is not None,('unrecognized required version',part))
        op,b=match.groups();b=version_tuple(b)
        k=max(len(a),len(b));x=a+(0,)*(k-len(a));y=b+(0,)*(k-len(b))
        require({'>=':x>=y,'<=':x<=y,'==':x==y,'>':x>y,'<':x<y,'!=':x!=y}[op],(v,spec))
    return True
def active(marker,py):
    if not marker:return True
    marker=marker.strip().replace('"',"'")
    # All declared optional extras in this closure are omitted; an OR expression is not presumed optional.
    if 'extra ==' in marker and not re.search(r'\bor\b',marker):return False
    match=re.fullmatch(r"python_version\s*([<>]=?|==|!=)\s*'([0-9.]+)'",marker)
    if match:
        op,b=match.groups();x=version_tuple('.'.join(py.split('.')[:2]));y=version_tuple(b)
        return {'>=':x>=y,'<=':x<=y,'==':x==y,'>':x>y,'<':x<y,'!=':x!=y}[op]
    if re.fullmatch(r"(?:platform_system|sys_platform|os_name)\s*==\s*'(?:Windows|win32|nt)'",marker):return False
    raise AssertionError(('unrecognized actual dependency marker',marker))
expected_edges={'flask':{'blinker','click','itsdangerous','jinja2','markupsafe','werkzeug'},'blinker':set(),'click':set(),'itsdangerous':set(),'jinja2':{'markupsafe'},'werkzeug':{'markupsafe'},'markupsafe':set(),'importlib_metadata':{'zipp'},'zipp':set()}
marker_receipt={}
for py in ('3.9.25','3.12.13'):
    edges={}
    for name,v,filename,*_ in pins:
        n=normalize_name(name);rec=all_receipts[filename]
        require(spec_ok(py,rec['requires_python']),filename)
        deps=set()
        for req in rec['requires_dist']:
            req,_,marker=req.partition(';')
            if not active(marker,py):continue
            match=re.fullmatch(r'\s*([A-Za-z0-9_.-]+)\s*(.*?)\s*',req)
            require(match is not None,req)
            dep=normalize_name(match.group(1))
            require(dep in versions,('unlocked required dependency',filename,dep))
            require(spec_ok(versions[dep],match.group(2)),(filename,req))
            deps.add(dep)
        expected=expected_edges[n]|({'importlib_metadata'} if n=='flask' and py=='3.9.25' else set())
        require(deps==expected,(filename,py,deps,expected))
        edges[filename]=sorted(deps)
    marker_receipt[py]=edges
dump('dependency-markers',marker_receipt)
# Exact authoritative original Flask package equality between public wheel and sdist.
sw=P(roots['Flask-sdist'])/'src/flask';ww=P(roots['Flask'])/'flask'
sfiles={p.relative_to(sw).as_posix():sha(p) for p in sw.rglob('*') if p.is_file()}
wfiles={p.relative_to(ww).as_posix():sha(p) for p in ww.rglob('*') if p.is_file()}
require(sfiles==wfiles,('Flask original wheel/sdist mismatch',set(sfiles)^set(wfiles)))
tutorial=P(roots['Flask-sdist'])/'examples/tutorial'
require(tutorial.is_dir(),tutorial)
expected=['flaskr/__init__.py','flaskr/auth.py','flaskr/blog.py','flaskr/db.py','flaskr/schema.sql','flaskr/static/style.css','flaskr/templates/base.html','flaskr/templates/auth/login.html','flaskr/templates/auth/register.html','flaskr/templates/blog/create.html','flaskr/templates/blog/index.html','flaskr/templates/blog/update.html','tests/conftest.py','tests/data.sql','tests/test_factory.py','tests/test_db.py','tests/test_auth.py','tests/test_blog.py','LICENSE.txt']
require(all((tutorial/n).is_file() for n in expected),expected)
ms=P(roots['MarkupSafe-sdist'])/'src'
require((ms/'markupsafe/_native.py').is_file() and not list(ms.rglob('*.so')),ms)
require('from ._speedups import' in (ms/'markupsafe/__init__.py').read_text() and 'from ._native import' in (ms/'markupsafe/__init__.py').read_text(),ms)
normal=[str(tutorial),*[roots[n] for n in ('Flask','blinker','click','itsdangerous','Jinja2','Werkzeug')],str(ms)]
extra=[roots['importlib_metadata'],roots['zipp']]
launch=work/'launch';launch.mkdir()
entry=launch/'flaskr_business.py';entry.write_bytes((P(__file__).parent/'entry.py').read_bytes())
seed=work/'original-data.sql';seed.write_bytes((tutorial/'tests/data.sql').read_bytes())
input_info={'normal':normal,'extra':extra,'tutorial':str(tutorial),'entry':str(entry),'entry_sha256':sha(entry),'seed':str(seed),'seed_sha256':sha(seed),'licenses':{n: {p:v['sha256'] for p,v in r['license_files'].items()} for n,r in all_receipts.items()}}
dump('inputs',input_info)
def snapshot():
    return {p.relative_to(inputs).as_posix():sha(p) for p in inputs.rglob('*') if p.is_file()}
before=snapshot();dump('immutable',before)
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_','LD_','DYLD_','VIRTUAL_ENV','CONDA_PREFIX'))}
env.update(PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONHASHSEED='0',PYTHONDONTWRITEBYTECODE='1',PYTHON_COLORS='0',TZ='UTC',LC_ALL='C.UTF-8')
bootstrap="""import os,sys,runpy,importlib,importlib.metadata,importlib.util
paths=sys.argv[1].split(os.pathsep)
sys.path[:0]=paths
names=('flask','blinker','click','itsdangerous','jinja2','werkzeug','markupsafe','flaskr')
for n in names:
    m=importlib.import_module(n)
    assert any(os.path.realpath(m.__file__).startswith(os.path.realpath(p)+os.sep) for p in paths),(n,m.__file__)
assert 'markupsafe._native' in sys.modules and 'markupsafe._speedups' not in sys.modules
if sys.version_info<(3,10):
    for n in ('importlib_metadata','zipp'):
        m=importlib.import_module(n)
        assert any(os.path.realpath(m.__file__).startswith(os.path.realpath(p)+os.sep) for p in paths)
    assert importlib.metadata.version('importlib_metadata')=='8.7.0'
    assert importlib.metadata.version('zipp')=='3.23.1'
else:
    assert importlib.util.find_spec('importlib_metadata') is None and importlib.util.find_spec('zipp') is None
for n,v in (('flask','3.1.3'),('blinker','1.9.0'),('click','8.1.8'),('itsdangerous','2.2.0'),('jinja2','3.1.6'),('werkzeug','3.1.9')):
    assert importlib.metadata.version(n)==v,(n,v)
sys.argv=sys.argv[2:]
runpy.run_path(sys.argv[0],run_name='__main__')
"""
cases=('hello','anonymous','static','index','login','update','create','delete','author','missing')
oracles={}
for version,cp,paths in [('3.9.25',os.environ['CP39'],normal+extra),('3.12.13',sys.executable,normal)]:
    r=sp.run([cp,'-IBS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],capture_output=True,check=True,env=env)
    require(r.stdout.decode().strip()=='cpython '+version,r.stdout)
    for case in cases:
        cwd=work/('cp-'+version+'-'+case);cwd.mkdir()
        args=[str(entry),str(seed),str(cwd/'test.sqlite'),case]
        p=sp.run([cp,'-IBS','-c',bootstrap,os.pathsep.join(paths),*args],cwd=cwd,env=env,capture_output=True,timeout=120)
        label='cp-'+version+'-'+case
        (proof/(label+'.stdout.raw')).write_bytes(p.stdout);(proof/(label+'.stderr.raw')).write_bytes(p.stderr)
        rec={'exit':p.returncode,'stdout_sha256':H(p.stdout),'stderr_sha256':H(p.stderr),'stdout_bytes':len(p.stdout),'stderr_bytes':len(p.stderr)}
        oracles[label]=rec;dump('oracles',oracles)
        print('FLASK_CP_ACTUAL',label,rec,p.stderr.decode('utf8','replace')[-1200:],flush=True)
        require(p.returncode==0 and not p.stderr,(label,p.stderr))
        require(snapshot()==before,(label,'immutable source changed'))
        if case=='static':
            require((cwd/'asset.raw').read_bytes()==(tutorial/'flaskr/static/style.css').read_bytes(),(label,'actual static bytes mismatch'))
        if (cwd/'dynamic.txt').is_file():shutil.copyfile(cwd/'dynamic.txt',proof/(label+'.dynamic.txt'))
for case in cases:
    a=oracles['cp-3.9.25-'+case];b=oracles['cp-3.12.13-'+case]
    print('FLASK_CP_DIFFERENTIAL',case,'full_stdout_stderr_exit_equal',a==b,flush=True)
print('FLASK_CP_GATE_OK',len(oracles),'original fixture-derived actual WSGI cases, not TCP',flush=True)
