"""Immutable neutral Reader shell, not the full package, not an AOT result."""
import shutil
import sys, os, hashlib, json, subprocess, tempfile
from pathlib import Path
from zipfile import ZipFile
from urllib.request import urlopen
from urllib.parse import urlparse
from collections import Counter
from hashlib import sha256
import ast
D=Path(os.environ['TZ_TRIAL'])
EXACT=D/'wheels'
def run(args,cwd):
    env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','LD_','RYUPY_'))}
    p=subprocess.run(args,cwd=cwd,capture_output=True,env=env,timeout=120)
    return p

cp=[Path(os.environ['CP9']),Path(os.environ['CP12'])]
def oracle(src):
    progs=[run([py,'-BS',src],src.parent) for py in cp]
    assert all(p.returncode==0 and not p.stderr for p in progs), [(p.returncode,p.stdout,p.stderr) for p in progs]
    assert progs[0].stdout==progs[1].stdout
    return progs[0].stdout
def exact():
    pins={'six-1.16.0':'8abb2f1d86890a2dfb989f9a77cfcfd3e47c2a354b01111771326f8aa26e0254','six-1.17.0':'4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274','python_dateutil-2.9.0.post0':'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427'}
    for version in ('1.16.0','1.17.0'):
        root=D/version
        root.mkdir(exist_ok=True)
        for key in ('six-'+version,'python_dateutil-2.9.0.post0'):
            wheel=EXACT/(key+'-py2.py3-none-any.whl')
            if not wheel.exists():
                distribution, version_number = key.split('-', 1)
                url = f'https://pypi.org/pypi/{distribution}/{version_number}/json'
                with urlopen(url, timeout=30) as stream:
                    files = json.load(stream)['urls']
                link, = [row['url'] for row in files if row['filename'] == wheel.name
                         and row['digests']['sha256'] == pins[key]]
                assert urlparse(link).scheme == 'https' and urlparse(link).hostname == 'files.pythonhosted.org'
                with urlopen(link, timeout=60) as stream:
                    wheel.write_bytes(stream.read())
            assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pins[key]
            print('wheel',wheel.name,pins[key])
            with ZipFile(wheel) as z:
                for name in z.namelist():
                    if name=='six.py' or (name.startswith('dateutil/') and name.endswith('.py')):
                        assert '..' not in Path(name).parts
                        z.extract(name,root)
        (root/'sample.py').write_bytes((D/'base/tests/projects/entries/dateutil_sample.py').read_bytes())
        assert oracle(root/'sample.py')==b'2020-01-31T10:20:30\n2020-02-29\n2\n'

exact()
E=Path(os.environ['TZ_EVIDENCE'])
phase=sys.argv[1]
cli=Path(sys.argv[2]).resolve()
def h(path):return sha256(path.read_bytes()).hexdigest()
def save(name,raw):
    (E/(phase+'-'+name)).write_bytes(raw)
assert phase in ('stock','pre','trial')
print('phase',phase,'CLI',h(cli),'runtime',h(Path(sys.argv[3])))
import io,tarfile
with ZipFile(EXACT/'python_dateutil-2.9.0.post0-py2.py3-none-any.whl') as z:
    with tarfile.open(fileobj=io.BytesIO(z.read('dateutil/zoneinfo/dateutil-zoneinfo.tar.gz'))) as tf:
        member=tf.getmember('America/New_York')
        assert member.isfile()
        print('member',member.name,member.size)
        zone=tf.extractfile('America/New_York').read()
assert sha256(zone).hexdigest()=='e9ed07d7bee0c76a9d442d091ef1f01668fee7c4f26014c0a868b19fe6c18a95'
for version_num in ('1.16.0','1.17.0'):
    folder=D/version_num
    (folder/'witness.tzif').write_bytes(zone)
    src=folder/'witness.py'
    src.write_text("""import datetime,sys,io,six,hashlib,struct,types\nfrom pathlib import Path
from dateutil import tz
assert six.__version__=='"""+version_num+"""'
seen=[]
original=tz.tzfile._read_tzfile.__code__
owner=sys.modules['dateutil.tz.tz']
assert tz.tzfile is owner.tzfile and owner.__spec__.name=='dateutil.tz.tz'
assert tz.tzfile._read_tzfile.__globals__ is vars(owner)
assert original.co_firstlineno==488 and original.co_name=='_read_tzfile'
path=Path(original.co_filename).resolve()
assert path==Path(owner.__spec__.origin).resolve()==Path('dateutil/tz/tz.py').resolve()
assert hashlib.sha256(path.read_bytes()).hexdigest()=='1149c474c7de4e15e263a978b21f7205a6d9eb7fcf3b3cb4d734ac87db619f5a'
children=[c for c in original.co_consts if isinstance(c,types.CodeType) and c.co_name=='<listcomp>' and c.co_firstlineno==627]
assert len(children)==(1 if sys.version_info[:2]==(3,9) else 0)
def trace(frame,event,arg):
    if frame.f_code is original and event=='line' and frame.f_lineno==627 and not seen:
        assert frame.f_globals is vars(owner)
        out=frame.f_locals['out']
        seen.append((out.trans_idx,out.ttinfo_list))
    if event=='call' and frame.f_code.co_name=='<listcomp>' and frame.f_code.co_firstlineno==627 and frame.f_back.f_code is original:
        assert frame.f_globals is frame.f_back.f_globals is vars(owner)
        assert frame.f_code is children[0]
        assert frame.f_locals['out'] is frame.f_back.f_locals['out']
        seen.append('listcomp')
    return trace
with open('witness.tzif','rb') as f:data=f.read()
sys.settrace(trace)
try: ny=tz.tzfile(io.BytesIO(data),'new-york')
finally: sys.settrace(None)
assert len(seen)==(2 if sys.version_info[:2]==(3,9) else 1)
indexes,items=seen[0]
assert len(indexes)==len(ny._trans_idx)>0
assert all(items[k] is row for k,row in zip(indexes,ny._trans_idx))
print(len(indexes),len(items),len(set(indexes)),ny.tzname(datetime.datetime(2020,7,1)),ny.tzname(datetime.datetime(2020,1,1)))
missing=Path('missing.tzif')
assert not missing.exists()
for src,typ in [(str(missing),FileNotFoundError),(io.BytesIO(b'BAD!'),ValueError),(io.BytesIO(b'TZif'),struct.error)]:
    try:tz.tzfile(src,'new-york')
    except Exception as exc:
        assert type(exc) is typ
        if isinstance(exc,ValueError):assert str(exc)=='magic not found'
        print(typ.__name__)
    else:raise AssertionError(src)
print(sys.version.split()[0],len(children),len(seen)-1)
for off in [42,datetime.timedelta(hours=-2)]:
    obj=tz.tzoffset('z',off)
    print(obj.utcoffset(None).total_seconds())
""")
    for py in cp:
        p=run([py,'-BS',src],folder)
        assert p.returncode==0 and not p.stderr,(p.stdout,p.stderr)
        save(version_num+py.name+str(cp.index(py))+'.raw',p.stdout)
        print(version_num,p.stdout)
tz=(D/'1.16.0/dateutil/tz/tz.py').read_bytes()
assert sha256(tz).hexdigest()=='1149c474c7de4e15e263a978b21f7205a6d9eb7fcf3b3cb4d734ac87db619f5a'
lines=tz.splitlines(True)
def original(prefix,lines,start,end):
    return prefix+b'\n'*(start-1-prefix.count(b'\n'))+b''.join(lines[start-1:end])
def stage(name,body,entry,mode='star'):
    folder=tempfile.TemporaryDirectory(dir=D)
    root=Path(folder.name)
    app=root/'src';pkg=app/'parcel';pkg.mkdir(parents=True)
    (pkg/'__init__.py').write_text('from .leaf import *\n')
    leaf=pkg/'leaf.py'
    leaf.write_bytes(body)
    if mode=='ambiguous':
        sub=pkg/'leaf';sub.mkdir();(sub/'__init__.py').write_bytes(body)
    if mode=='symlink':
        renamed=pkg/'real.py';leaf.rename(renamed);leaf.symlink_to(renamed)
    src=app/'app.py';src.write_text('import parcel\n'+entry)
    if mode=='ordinary':
        (pkg/'__init__.py').write_text('')
        src.write_text('import parcel.leaf as parcel\n'+entry)
    data=(D/'1.16.0/witness.tzif').read_bytes()
    assert sha256(data).hexdigest()=='e9ed07d7bee0c76a9d442d091ef1f01668fee7c4f26014c0a868b19fe6c18a95'
    (app/'ny.tzif').write_bytes(data)
    truth=oracle(src)
    save(name+'.cp',truth)
    print(name,'oracle',h(leaf),h(src),len(truth),sha256(truth).hexdigest(),flush=True)
    args=['--experimental-package-globals','--instance-module','parcel','--experimental-instance-star-source','parcel.leaf'] if mode!='ordinary' else ['--instance-module','parcel.leaf']
    output=root/'dist'
    p=run([cli,'--native',*args,'build',src,'--diagnostic-stages','-o',output],root)
    save(name+'.build',p.stderr)
    assert leaf.read_bytes()==body
    if phase=='stock':
        assert p.returncode==1 and not (output/'app').exists() and b'E0100' in p.stderr and b'leaf.py:342:' in p.stderr,p.stderr[-1200:]
        print('stock refusal :342')
        return
    assert p.returncode==0,p.stderr[-1500:]
    moved=output.rename(root/'搬迁 测试')
    (app/'ny.tzif').rename(moved/'ny.tzif')
    shutil.rmtree(app)
    assert not any(f.suffix in ('.py','.pyc') or 'python' in f.name.lower() for f in moved.rglob('*'))
    assert h(moved/'ny.tzif')==sha256(zone).hexdigest()
    runtime,=moved.rglob('RyuPy.Runtime.dll')
    assert h(runtime)==h(Path(sys.argv[3]))
    raw=(moved/'internal/module-environment.json').read_bytes()
    save(name+'.environment.json',raw)
    report=json.loads(raw)['modules']
    assert len(report)==3 and {r['module']:(r['execution'],r['compiled']) for r in report}=={'__main__':('LegacySingleton',True),'parcel':('LegacySingleton' if mode=='ordinary' else 'InstanceGlobals',True),'parcel.leaf':('InstanceGlobals',True)}
    assert all(r['hard'] and not r['catalog_authenticated'] and not r['candidate'] for r in report)
    source,=[r for r in report if r['module']=='parcel.leaf']
    assert source['reason']==('explicit-instance' if mode=='ordinary' else 'explicit-instance-star-source')
    fail={'dup':b'invalid signed slot declaration','private':b'invalid signed slot declaration','indirect':b'nonempty user __slots__ is not supported','unsigned':b'nonempty user __slots__ is not supported'}.get(name)
    if phase=='pre':fail=b'nonempty user __slots__ is not supported'
    if name=='surface':
        assert truth==b"True True\nbuffer\n"
        truth=b"False False\nunsupported\n"
    if name=='rejections':truth=b'unsupported\n'*5
    for pic in ['0','1']:
        key=name+pic
        proof=root/(key+'.jsonl')
        env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','LD_','RYUPY_'))}
        env.update(PATH='',PYTHONPATH='/missing',PYTHONHOME='/missing',RYUPY_PIC=pic,RYUPY_TEST_CIL_ENTRIES=str(proof),LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(root/'ld'))
        got=subprocess.run([moved/'app'],env=env,capture_output=True,cwd=moved,timeout=80)
        log,=root.glob('ld.*')
        ld=log.read_bytes()
        log.unlink()
        save(key+'.ld',ld)
        assert b'libcoreclr.so' in ld and b'calling init:' in ld and b'libpython' not in ld.lower()
        save(key+'.out',got.stdout)
        save(key+'.err',got.stderr)
        save(key+'.jsonl',proof.read_bytes())
        rows=[json.loads(x) for x in proof.read_bytes().splitlines()]
        assert [(r['module'],r['file']) for r in rows if r['kind']=='module']==[('__main__','app.py'),('parcel','__init__.py'),('parcel.leaf','leaf.py')]
        assert all(r['kind'] in ('module','function') and r['module'] in ('__main__','parcel','parcel.leaf') and r['qualname'] for r in rows)
        hits=[(r['qualname'],r['first_line']) for r in rows if r['module']=='parcel.leaf' and r['kind']=='function']
        if fail:
            assert got.returncode==1 and not got.stdout and got.stderr.endswith(b'NotImplementedError: '+fail+b'\n'),got
            if phase=='pre':assert b'line 328,' in got.stderr
            print(key,'refusal',fail)
            continue
        assert (got.returncode,got.stdout,got.stderr)==(0,truth,b''),got
        assert hits
        if name=='zone':
            assert truth.startswith(b'236 6 EST EDT\n236 25154107141552 25153603753552\n')
            assert hits==[('Reader._read_tzfile',488),('_tzfile.__init__',381)]+[('_get_supported_offset',1818),('_ttinfo.__init__',332)]*6+[('Reader._read_tzfile.<locals>.<listcomp>',627)],hits
        print(key,'ok',len(hits),sha256(got.stdout).hexdigest(),flush=True)
    folder.cleanup()
opening=b'class Reader:\n    def gather(self, out):\n        idx = 812\n'
exact_index=original(opening,lines,627,627)+b'        return idx\n'
assert exact_index.splitlines(True)[626]==lines[626]
sample="""class Rows:pass
def n(data,p):
    return data[p]*16777216+data[p+1]*65536+data[p+2]*256+data[p+3]
with open('ny.tzif','rb') as f:
    blob=f.read()
assert blob[:4]==b'TZif'
length=n(blob,32)
k=n(blob,36)
start=44+4*length
records=start+length
out=Rows()
out.trans_idx=tuple(blob[start:records])
out.ttinfo_list=[]
for j in range(k):
    out.ttinfo_list.append([blob[records+6*j:records+6*j+6]])
previous=out.trans_idx
ret=parcel.Reader().gather(out)
print(ret,length,k,len(out.trans_idx),previous is not out.trans_idx)
ok=0
for j in range(length):
    if out.trans_idx[j] is out.ttinfo_list[previous[j]]:ok+=1
print(ok,out.trans_idx[0] is out.trans_idx[-1])
"""
ordered="""events=[]
fail=ValueError('bad index')
class It:
    def __init__(self):
        self.i=0
    def __iter__(self):
        events.append('iter')
        return self
    def __next__(self):
        n=self.i
        self.i+=1
        events.append(('next',n))
        if n>=3:raise StopIteration()
        return n
class Table:
    def __getitem__(self,k):
        events.append(('get',k))
        if k==1:raise fail
        return k
class Rows:
    @property
    def ttinfo_list(self):
        events.append('table')
        return Table()
rows=Rows()
original=It()
rows.trans_idx=original
try:parcel.Reader().gather(rows)
except ValueError as e:print(e is fail,rows.trans_idx is original,original.i,events)
"""
real=original(b'import datetime\nimport sys\nimport os\nimport struct\n',lines,328,385)
real+=b'class Reader:\n'
real=original(real,lines,488,710)
real=original(real,lines,1817,1828)
assert real.splitlines(True)[487:710]==lines[487:710]
realmain="""with open('ny.tzif','rb') as f:
    result=parcel.Reader()._read_tzfile(f)
print(len(result.trans_idx),len(result.ttinfo_list),result.ttinfo_std.abbr,result.ttinfo_dst.abbr)
"""

realmain+=sample[sample.index("def n("):sample.index("out=Rows()")]+"""
pairs=0
u=0
l=0
for j in range(length):
    if result.trans_idx[j] is result.ttinfo_list[blob[start+j]]:pairs+=1
    u+=(j+1)*result.trans_list_utc[j]
    l+=(j+1)*result.trans_list[j]
print(pairs,u,l)
for t in result.ttinfo_list:
    print(t.offset,t.isdst,t.abbr,t.isstd,t.isgmt,t.delta.total_seconds(),t.dstoffset.total_seconds())
"""
invalid_zone="""import struct
import io
reader=parcel.Reader()
try:reader._read_tzfile(io.BytesIO(b'BAD!'))
except ValueError as ex:print(str(ex))
try:reader._read_tzfile(io.BytesIO(b'TZif'))
except Exception as ex:print(type(ex) is struct.error,str(ex))
try:
    with open('missing.tzif','rb') as ff:
        reader._read_tzfile(ff)
except FileNotFoundError:print('missing')
"""
decl=b"""class Record(object):
    __slots__=['b','a']
    def get(self):
        return self.a,self.b
"""
entry="""R=parcel.Record
d=R.__slots__
x=R()
print(d is x.__slots__,d,hasattr(x,'__dict__'),hasattr(x,'a'))
x.a=123
x.b=456
print(x.get())
d.append('q')
d[0]='p'
print(d is R.__slots__,d is x.__slots__,x.get())
for k in ['q','p']:
    try:setattr(x,k,1)
    except AttributeError:print('no',k)
R.__slots__=['z']
print(R.__slots__ is x.__slots__,x.__slots__,d is x.__slots__)
y=R()
y.a=7
y.b=8
print(y.get(),x.get())
try:y.z=1
except AttributeError:print('no z')
delattr(y,'a')
print(hasattr(y,'a'),x.a)
"""
proto=b"""import struct
def check(format,data):
    return struct.calcsize(format),struct.unpack(format,data)
"""
cases=[]
import struct
for prefix in ['<','>','!','=']:
    for fmt in ['','0I','3x','bB','hH','iI','lL','qQ','2x3b 2x4B','6l','lbb','BBIxx','2I','236B']:
        size=struct.calcsize(prefix+fmt)
        data=bytes((255-13*i)%256 for i in range(size))
        cases.append((prefix+fmt,data))
integer='for fmt,data in '+repr(cases)+''':
    print(parcel.check(fmt,data))
print(parcel.check(b">H",memoryview(b"xxxx")[1:3]))
print(parcel.check(b">H",bytearray(b"\\x01\\x05")))
'''
invalid=b"""import struct
import _struct
Problem=struct.error
def verify(fmt,data):
    try:
        return struct.unpack(fmt,data)
    except Problem as e:
        return type(e) is Problem, type(e).__name__, type(e).__module__, str(e)
"""
iv="""for f,b in [('>I',b'x'),('>i',b'12345'),('>z',b''),('>2 h',b''),('>0z',b''),('>2',b''),('>\\x00',b''),('>999999999999999999999I',b''),('>9223372036854775807I',b'')]:
    print(parcel.verify(f,b))
"""
aliases=b"""import struct
import _struct
def check():
    return (struct is not _struct,struct.error is _struct.error,struct.unpack is _struct.unpack,
            struct.calcsize is _struct.calcsize,issubclass(struct.error,Exception),struct.error.__name__,struct.error.__module__)
"""
rej=b"""import struct
def check(f):
    try:
        struct.calcsize(f)
        print('supported')
    except NotImplementedError:print('unsupported')
"""
gzipfile=cp[1].resolve().parent.parent/'lib/python3.12/gzip.py'
gz=gzipfile.read_bytes()
assert sha256(gz).hexdigest()=='ea6e194b9df26398bf0d5215e63320c7b9d801b2d8b723fb9c80619df48076e9'
gl=gz.splitlines(True)
gh=original(b'import struct\nfrom gzip import BadGzipFile\n'+gl[19],gl,447,497)+b'\nread_header=_read_gzip_header\n'
ga="""from io import BytesIO
for blob in [b'\\x1f\\x8b\\x08\\x00\\x04\\x03\\x02\\x01\\x00\\xffz',b'\\x1f\\x8b\\x08\\x1e\\x04\\x03\\x02\\x01\\x00\\xff\\x02\\x00QQtest\\x00sample\\x00\\x00\\x00z',b'']:
    stream=BytesIO(blob)
    print(parcel.read_header(stream),stream.read())
"""

stage('zone',real,realmain)
if phase=='trial':
    stage('errors',real,invalid_zone)
    stage('decl',decl,entry)
    stage('dup',decl.replace(b"'b'",b"'a'"),"print(1)")
    stage('private',decl.replace(b"'b'",b"'__secret'"),"print(1)")
    stage('indirect',b"fields=['b','a']\n"+decl.replace(b"['b','a']",b"fields"),"print(1)")
    stage('unsigned',decl,"print(1)",'ordinary')
    stage('integer',proto,integer)
    stage('header',gh,ga)
    stage('invalid',invalid,iv)
    stage('aliases',aliases,"print(parcel.check())")
    stage('rejections',rej,"for fmt in ['@l','i','<f','>d','!s']:parcel.check(fmt)")
    stage('order',exact_index,ordered)
    stage('surface',b"""import struct
def inspect():
    print(hasattr(struct,'pack'),hasattr(struct,'unpack_from'))
    try:
        struct.unpack('>H',memoryview(b'1234')[::2])
    except NotImplementedError:print('unsupported')
    except Exception:print('buffer')
""","parcel.inspect()")
    for version in ('1.16.0','1.17.0'):
        src=D/version/'sample.py'
        out=D/version/'dist'
        p=run([cli,'--native','--experimental-package-globals','--instance-module','dateutil','--instance-module','dateutil.tz','--experimental-instance-star-source','dateutil.tz.tz','build',src,'--diagnostic-stages','-o',out],D/version)
        save(version+'.full-refusal',p.stderr)
        assert p.returncode==1 and b'E0100' in p.stderr and b'tz.py:1340:21' in p.stderr and not (out/'sample').exists(),p.stderr[-1000:]
        print('real package rejection',version,':1340')
