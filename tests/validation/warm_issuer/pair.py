"""单行与三行的未改上游原字节与另一组独立名字。仅锁定隔离 JIT 输入，不代替完整上游结果。"""
import hashlib,os,shutil,subprocess as sp,sys,tarfile,tempfile
from pathlib import Path
assert __debug__ and sys.version_info[:3] in [(3,9,25),(3,12,13)]
digest=lambda v:hashlib.sha256(v).hexdigest()
dist=Path(sys.argv[1])
assert digest(dist.read_bytes())=='a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'
with tarfile.open(dist) as z:
    def lines(f):
        return z.extractfile('pyparsing-3.1.2/pyparsing/'+f+'.py').read().splitlines(keepends=True)
    outer=b''.join(lines('__init__')[131:134])
    inner=lines('core')[49]
assert outer==b'from .core import __diag__, __compat__\nfrom .results import *\nfrom .core import *  # type: ignore[misc, assignment]\n'
assert inner==b'from .results import ParseResults, _ParseResultsWithOffset\n'
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_'))}
def observe(stderr,owner,dep,issuer):
    o=owner; i=owner+'.'+issuer; d=owner+'.'+dep
    events=[];ids={}
    for row in stderr.decode().splitlines():
        mark,phase,name,*cols=row.split()
        m,dct,cached,k1,k2,left,right,dd,ii=map(int,cols)
        assert mark=='WR' and cached==1 and m and dct and m!=dct
        assert ids.setdefault(name,(m,dct))==(m,dct)
        events.append((phase,name,(k1,k2,left,right,dd,ii)))
    assert len(ids)==len(set(v[0] for v in ids.values()))==len(set(v[1] for v in ids.values()))==3
    assert [(a,b) for a,b,_ in events]==[
        ('enter',o),('enter',i),('suspended',o),('enter',d),('suspended',o),
        ('done',d),('done',i),('store',o),('store',o),('warm',d),('warm',i),('done',o)],events
    a,b,x,y,dd,ii=events[-1][2]
    assert a and b and x and not y and dd==ids[d][0] and ii==ids[i][0]
    y=events[5][2][3]
    assert y and len({a,b,x,y,dd,ii})==6
    assert events[5][2]==events[9][2]==(0,0,x,y,0,0)
    assert events[6][2]==events[10][2]==(a,b,x,y,0,0)
    assert events[7][2]==(a,0,0,0,dd,ii) and events[8][2]==(a,b,0,0,dd,ii)
def exercise(root,p,d,i,a,b,x,y,owner,source):
    src=root/'inputs'; base=src/p
    first,second,third=owner.splitlines(keepends=True)
    code=f'''import {p}
u = {p}
w = u.{i}
v = u.{d}
print([k for k in u.__dict__ if k == "{a}" or k == "{b}" or not k.startswith("_")])
print(u.{a} is w.{a}, u.{b} is w.{b}, u.{a} is not u.{b})
print(u.{x} is v.{x}, w.{x} is v.{x}, w.{y} is v.{y}, "{y}" in u.__dict__)
old = w.{a}
old.append(8)
w.{a} = [9]
print(u.{a}, w.{a}, u.{a} is old, u.{x} is old)
'''
    def write(outer=owner,inner=source,values=f'{a}=[]\n{b}=[]\ntail=1\n'.encode(),extra=b''):
        base.mkdir(parents=True,exist_ok=True)
        (src/'main.py').write_text(code)
        (base/'__init__.py').write_bytes(outer)
        (base/(i+'.py')).write_bytes(inner+values)
        (base/(d+'.py')).write_bytes(f'{x}=[]\n{y}=[]\nother=2\n'.encode()+extra)
    write()
    ref=sp.run([sys.executable,'-EBS',src/'main.py'],env=env,cwd=root,capture_output=True,timeout=25)
    print('CP',sys.version.split()[0],p,digest(owner),digest(source),ref.returncode,ref.stdout.decode(),ref.stderr.decode())
    assert ref.returncode==0 and not ref.stderr and len(ref.stdout.splitlines())==4
    if len(sys.argv)==2:return
    cli=Path(sys.argv[2]).resolve(strict=True)
    def build(tag,deny=True):
        dst=root/tag; dst.mkdir()
        r=sp.run([cli,'--native','--experimental-package-globals','--instance-module',p,
                  '--experimental-instance-star-plan',p+'.'+d+','+p+'.'+i,'build',src/'main.py','-o',dst],
                 capture_output=True,env=env,cwd=root,timeout=90)
        print(tag,p,r.returncode,r.stderr.decode()[:540],flush=True)
        if deny:
            assert r.returncode==1 and b'E0100' in r.stderr and '有序实例星号'.encode() in r.stderr
            assert not (dst/'main').exists()
        else:assert r.returncode==0,r.stderr
        return dst
    if sys.argv[3]=='before':build('before');return
    dst=build('after',False);moved=root/'移 动';dst.rename(moved)
    shutil.rmtree(src)
    pe=(moved/'internal/main.dll').read_bytes()
    assert all(n+b'\0' in pe for n in [b'RelativeImport',b'RelativeImportAttr',b'StoreName',b'ImportOrderedInstanceStar'])
    assert b'ReadOrderedParent\0' not in pe
    assert not any(f.suffix in ('.py','.pyc') or 'libpython' in f.name.lower() or f.name=='ryupy-cpython.json' for f in moved.rglob('*'))
    for probe in [False,True]:
        e=dict(env,PATH='',PYTHONPATH='/missing',PYTHONHOME='/missing')
        if probe:e.update(RYUPY_TEST_PAIR='1',RYUPY_TEST_RETRY_KEYS=','.join([a,b,x,y,d,i]))
        r=sp.run([moved/'main'],cwd=moved,env=e,capture_output=True,timeout=25)
        print('JIT',p,probe,digest(pe),digest((moved/'internal/RyuPy.Runtime.dll').read_bytes()),r.returncode,r.stdout.decode(),r.stderr.decode(),flush=True)
        assert r.returncode==0 and r.stdout==ref.stdout
        if probe:observe(r.stderr,p,d,i)
        else:assert not r.stderr
    for index,changes in enumerate([
        dict(outer=first+third+second),dict(outer=second+first+third),
        dict(outer=first.replace(b.encode(),a.encode())+second+third),
        dict(outer=first.replace(b.encode(),(b+' as '+a).encode())+second+third),
        dict(outer=first+f'{a}=[]\n'.encode()+second+third),
        dict(inner=f'from . import {a}, {b}\n'.encode()),
        dict(inner=source.replace(y.encode(),x.encode())),dict(inner=b''),
        dict(values=f'{a}=[]\n'.encode()),dict(values=f'{a}=[]\n{b}=[]\n{d}=[]\n'.encode()),
        dict(extra=b'__all__=[]\n'),dict(extra=b'def __getattr__(key): return 3\n')
    ]):
        write(**changes);build('deny'+str(index))
for args in [
    ('sample','results','core','__diag__','__compat__','ParseResults','_ParseResultsWithOffset',outer,inner),
    ('port','first','second','_seed','_color','mark','_info',
     b'from .second import _seed, _color\nfrom .first import *\nfrom .second import *\n',b'from .first import mark, _info\n')
]:
    with tempfile.TemporaryDirectory() as td:exercise(Path(td),*args)

# 完整包另行验证：不用裁下的区间、替身模块或先验可见名代替原包。
if len(sys.argv)>2 and sys.argv[3]=='after' and sys.version_info[:3]==(3,12,13):
    sys.path.insert(0,str(Path.cwd()/'tests'))
    import fetch_projects
    entry=Path.cwd()/'tests/projects/entries/pyparsing_sample.py'
    assert digest(entry.read_bytes())=='a8a097e28016d41efe5aca02b8a62615dee5da648b3f7a06119363c9ea121584'
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); pkg=fetch_projects.extract(dist,root/'source')/'pyparsing'
        lock={p:digest(p.read_bytes()) for p in pkg.rglob('*.py')}
        with tarfile.open(dist) as tar:
            assert lock=={pkg/f.name.split('/',2)[2]:digest(tar.extractfile(f).read()) for f in tar
                if f.isfile() and f.name.startswith('pyparsing-3.1.2/pyparsing/') and f.name.endswith('.py')}
        for mode,more in [('plain-instance',[]),('explicit-pair',['--experimental-instance-star-plan','pyparsing.results,pyparsing.core'])]:
            dest=root/mode;dest.mkdir()
            r=sp.run([Path(sys.argv[2]).resolve(strict=True),'--native','--experimental-package-globals',
                      '--instance-module','pyparsing',*more,'build',entry,'-o',dest,'-I',pkg.parent],
                     env=env,cwd=root,capture_output=True,timeout=90)
            print('real',mode,r.returncode,r.stderr.decode().replace(td,'<work>')[:1800],flush=True)
            assert r.returncode==1 and b'E0100' in r.stderr and not (dest/entry.stem).exists()
            assert lock=={p:digest(p.read_bytes()) for p in pkg.rglob('*.py')}
