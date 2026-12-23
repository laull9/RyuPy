"""AOT is not tested. Only direct, static, signed metaclasses are admitted."""
import sys, os, hashlib, json, subprocess, tempfile
from pathlib import Path
from zipfile import ZipFile
from urllib.request import urlopen
from urllib.parse import urlparse
from collections import Counter
from hashlib import sha256
import ast
D=Path(os.environ['META_TRIAL'])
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

controls = {
    'fresh': '''events = []
class Root(type):
    def __init__(cls, *args, **kwargs):
        cls.__memo = None
        super(Root, cls).__init__(*args, **kwargs)
        events.append(args[0])
    def __call__(cls):
        if cls.__memo is None:
            cls.__memo = super(__class__, cls).__call__()
        return cls.__memo
    def owner(cls):
        return __class__
def new():
    return Root("Shared", (), {"__module__": __name__, "__slots__": ()})
a = new()
b = new()
print(a is not b, a() is a(), b() is b(), a() is not b())
print(a.owner() is Root, b.owner() is Root, events)
''',
    'stale': '''class Meta(type):
    def __call__(cls):
        return super(Meta, cls).__call__()
class Other(type):
    pass
class Token(metaclass=Meta):
    __slots__ = ()
saved = Token()
Meta = Other
try:
    Token()
except TypeError:
    print("stale", type(saved) is Token)
''',
    'pool': '''events = []


class Pool(type):
    def __init__(cls, *args, **kwargs):
        events.append((args[0], len(args[1])))
        cls.__cache = None
        super(Pool, cls).__init__(*args, **kwargs)

    def __call__(cls, number):
        if cls.__cache is None:
            maker = super(Pool, cls).__call__
            print(maker.__self__ is cls, maker.__objclass__ is type, maker.__name__)
            cls.__cache = maker(number)
        return cls.__cache

    def owner(cls):
        return __class__


class First(metaclass=Pool):
    __slots__ = ()

    def __init__(self, number):
        events.append(number)


class Second(metaclass=Pool):
    __slots__ = ()

    def __init__(self, number):
        events.append(number + 1)


a = First(4)
b = Second(10)
print(a is First(8), b is Second(11), a is not b, First.owner() is Pool)
print(First._Pool__cache is a, Second._Pool__cache is b, events)
''',
    'badbase': '''class Fake(type):
    pass
class Maker(type):
    def __call__(cls):
        return super(Fake, cls).__call__()
class Unit(metaclass=Maker):
    __slots__=()
try:
    Unit()
except TypeError as e:
    print(type(e).__name__)
''',
    'memo': '''events=[]
class Memo(type):
    def __init__(cls, title, roots, fields):
        events.append((title, len(roots)))
        super(Memo, cls).__init__(title, roots, fields)
    def __call__(cls, x):
        events.append(x)
        return super(Memo, cls).__call__(x)
class Unit(metaclass=Memo):
    __slots__=()
    def __init__(self,x):
        events.append(x+1)
print(type(Unit(9)) is Unit, events)
''',
    'omit': '''class Brand(type):
    def __call__(cls):
        return super().__call__()
class Token(metaclass=Brand):
    __slots__=()
print(type(Token()) is Token)
''',
    'leak': '''stash=[]
class Meta(type):
    def __init__(cls,n,b,ns):
        stash.append(super(Meta,cls).__call__)
        raise ValueError("stop")
try:
    class Token(metaclass=Meta):
        __slots__=()
except ValueError:
    print(type(stash[0]()).__name__)
''',
}
def h(f):return sha256(f.read_bytes()).hexdigest()
exact()
cli=Path(sys.argv[1])
probe=sys.argv[2]=='trial'
proof=Path(sys.argv[3])
proof.mkdir(exist_ok=True)
tz=(D/'1.16.0/dateutil/tz/_factories.py').read_bytes().splitlines(True)
assert tz==(D/'1.17.0/dateutil/tz/_factories.py').read_bytes().splitlines(True)
cases={
 'body':(b'\n'*7 + b''.join(tz[7:22]) + b"""
class A(metaclass=_TzSingleton):
    __slots__=()
class B(metaclass=_TzSingleton):
    __slots__=()
class Plain(metaclass=_TzFactory):
    __slots__=()
a=A()
b=B()
print(a is A(), b is B(), a is not b)
print(A._TzSingleton__instance is a, B._TzSingleton__instance is b)
print(Plain.instance() is not Plain.instance(), type(Plain.instance()) is Plain)
""",{'_TzSingleton.__init__':2,'_TzSingleton.__call__':4,'_TzFactory.instance':3}),
 'pool':(None,{'Pool.__init__':2,'Pool.__call__':4,'Pool.owner':1,'First.__init__':1,'Second.__init__':1}),
 'fresh':(None,{'new':2,'Root.__init__':2,'Root.__call__':6,'Root.owner':2}),
 'stale':(None,{'Meta.__call__':2}),
 'badbase':(None,{'Maker.__call__':1}),
 'memo':(None,{'Memo.__init__':1,'Memo.__call__':1,'Unit.__init__':1})
}
print('CLI',cli.name,h(cli),flush=True)
for key,(src,hits) in cases.items():
    if src is None:src=controls[key].encode()
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        work=Path(tmp)
        source=work/'app.py'
        source.write_bytes(src)
        print('source', key, sha256(src).hexdigest(),flush=True)
        oracle_stdout=oracle(source)
        out=work/'dist'
        r=run([cli,'--native','build',source,'--diagnostic-stages','-o',out],work)
        if not probe:
            assert r.returncode==1 and not r.stdout and b'E0300' in r.stderr and not (out/'app').exists(), (r.stdout,r.stderr[:600])
            print(key,'refused E0300',flush=True)
            continue
        assert r.returncode==0, (key,r.stderr[:600])
        assert source.read_bytes()==src
        moved=out.rename(work/'搬迁 例')
        source.unlink()
        report=json.loads((moved/'internal/module-environment.json').read_bytes())
        assert [(m['module'],m['execution'],m['compiled']) for m in report['modules']]==[('__main__','LegacySingleton',True)]
        assert not any(f.suffix in ('.py','.pyc') or 'python' in f.name.lower() for f in moved.rglob('*'))
        dll=next(moved.rglob('RyuPy.Runtime.dll'))
        assert h(dll)==h(Path(sys.argv[4]))
        names={}
        for node in ast.parse(src).body:
            if isinstance(node,ast.FunctionDef):names[node.name]=node.lineno
            if isinstance(node,ast.ClassDef):
                for fn in node.body:
                    if isinstance(fn,ast.FunctionDef):names[node.name+'.'+fn.name]=fn.lineno
        for pic in ['0','1']:
            path=proof/(key+pic+'.jsonl')
            env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','LD_','RYUPY_'))}
            env.update(PATH='',PYTHONHOME='/missing',PYTHONPATH='/missing',RYUPY_PIC=pic)
            if probe:env['RYUPY_TEST_CIL_ENTRIES']=str(path)
            got=subprocess.run([moved/'app'],env=env,capture_output=True,cwd=work,timeout=75)
            assert (got.returncode,got.stdout,got.stderr)==(0,oracle_stdout,b''),(key,pic,got.stdout,got.stderr)
            if probe:
                rows=[json.loads(line) for line in path.read_bytes().splitlines()]
                assert rows[0]['kind']=='module'
                assert all(r['module']=='__main__' and r['file']=='app.py' for r in rows)
                assert all(r['kind']=='function' and names[r['qualname']]==r['first_line'] for r in rows[1:]),rows
                assert Counter(r['qualname'] for r in rows[1:])==hits,rows
            print(key,pic,'src',sha256(src).hexdigest()[:12],'dll',h(dll)[:12],'stdout',got.stdout,'events',hits if probe else None,flush=True)

def refused(tag,source,markers,flags):
    with tempfile.TemporaryDirectory(dir=D) as td:
        cwd=Path(td)
        target=cwd/'out'
        proc=run([cli,'--native',*flags,'build',source,'--diagnostic-stages','-o',target],cwd)
        err=proc.stderr.decode()
        assert proc.returncode==1 and not proc.stdout and not (target/source.stem).exists(),tag
        summary='\n'.join(line for line in err.splitlines() if not line.startswith('[ryupy-stage]'))
        assert all(m in summary[:580] for m in markers),(tag,summary[:600])
        (proof/(tag+'.txt')).write_text(err)
        print('refusal',tag,markers)

if probe:
    for tag,marker in [('omit','类 cell 仅支持本声明直接方法与显式两参 super'), ('leak','不支持类关键字参数')]:
        with tempfile.TemporaryDirectory(dir=D) as td:
            path=Path(td)/'app.py'
            path.write_text(controls[tag])
            assert oracle(path)==(b'True\n' if tag=='omit' else b'Token\n')
            refused(tag,path,[marker],[])
for six in ['1.16.0','1.17.0']:
    flags=['--experimental-package-globals','--instance-module','dateutil','--instance-module','dateutil.tz']
    src=D/six/'sample.py'
    refused('direct-'+six,src,['E0100','dateutil/tz/__init__.py:2:17'],flags)
    flags+=['--experimental-instance-star-source','dateutil.tz.tz']
    markers=['E0100','dateutil/tz/tz.py:121:30','__class__'] if probe else ['E0300','dateutil/tz/_factories.py:8:1']
    refused('complete-'+six,src,markers,flags)
