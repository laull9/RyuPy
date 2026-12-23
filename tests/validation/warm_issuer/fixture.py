"""四文件真入口、独立受控变形与搬迁 JIT。预期只取当次固定版本 CPython。"""
import sys, tempfile, os, hashlib, shutil, subprocess as sp
from pathlib import Path
assert __debug__ and sys.version_info[:3] in [(3,9,25),(3,12,13)]
FILES={
'main.py':"""import yard
print([k for k in yard.__dict__ if k == '_link' or not k.startswith('_')])
print([k for k in yard.view.__dict__ if k == '_link' or not k.startswith('_')])
source = yard.basis
reader = yard.view
before = reader.bucket
print(before is reader._link, reader.saved is yard._link, reader.saved is source.bucket)
source.bucket.append(9)
source.bucket = [2]
print(reader.bucket, source.bucket, yard.bucket is before, reader.saved is before)
""",
'yard/__init__.py':"""from .basis import _link
from .basis import *
from .view import *
""",
'yard/basis.py':"""bucket = []
_link = bucket
unit = 23
""",
'yard/view.py':"""from . import _link
from .basis import *
saved = _link
""",
}
def put(base, files):
    for name,body in files.items():
        path=base/name;path.parent.mkdir(exist_ok=True,parents=True);path.write_text(body)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    src=root/'source'
    put(src,FILES)
    cp=sp.run([sys.executable,'-EBS',src/'main.py'],cwd=root,capture_output=True,timeout=25)
    assert all((src/p).read_text()==body for p,body in FILES.items())
    assert cp.returncode==0 and cp.stdout and len(cp.stdout.splitlines())==4 and not cp.stderr,cp
    print('CP',sys.version.split()[0],hashlib.sha256(cp.stdout).hexdigest())
    if len(sys.argv)>1:
        tool=Path(sys.argv[1]).resolve(strict=True)
        env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_'))}
        def build(name,args=(),select='yard.basis,yard.view:_link'):
            dest=root/name
            dest.mkdir()
            result=sp.run([tool,'--native','--experimental-package-globals','--instance-module','yard','--experimental-instance-star-plan',select,'build',src/'main.py','-o',dest,*args],env=env,cwd=root,capture_output=True,timeout=100)
            print(name,result.returncode,result.stderr.decode()[:190])
            return dest,result
        if sys.argv[2:]==['baseline']:
            dest,r=build('baseline')
            assert r.returncode==1 and b'E0100' in r.stderr and not (dest/'main').exists()
        else:
            assert not sys.argv[2:]
            for label,source in [('early','from .basis import *\nfrom . import _link\n'),
                ('wrong','from . import _link\nfrom .view import *\n'),
                ('repeated',FILES['yard/view.py']+'from .basis import *\n'),
                ('write','from . import _link\nsaved = _link\nfrom .basis import *\n'),
                ('gap','from . import _link\npass\nfrom .basis import *\n'),
                ('overlap',FILES['yard/view.py'].replace('saved = ','unit = ')),
                ('alias','from . import _link as renamed\nfrom .basis import *\n')]:
                put(src,{'yard/view.py':source})
                dest,r=build(label)
                assert r.returncode==1 and b'E0100' in r.stderr and '不授权子模块发现'.encode() in r.stderr and not (dest/'main').exists()
            put(src,FILES)
            dest,r=build('denied',select='yard.basis,yard.view')
            assert r.returncode==1 and b'E0100' in r.stderr and not (dest/'main').exists()
            dest,r=build('positive')
            assert r.returncode==0,r
            moved=root/'迁移 JIT'
            dest.rename(moved);shutil.rmtree(src)
            dll=moved/'internal/main.dll'
            assert not any(p.suffix in ('.py','.pyc') or 'libpython' in p.name.lower() or p.name=='ryupy-cpython.json' for p in moved.rglob('*'))
            assert all((s+b'\0') in dll.read_bytes() for s in [b'BindWarmIssuer',b'ImportWarmIssuer',b'ReadOrderedParent'])
            app=sp.run([moved/'main'],cwd=moved,capture_output=True,env=dict(env,PATH='',PYTHONHOME='/missing',PYTHONPATH='/missing'),timeout=20)
            assert app.returncode==0 and app.stdout==cp.stdout and not app.stderr,app
            print('moved explicit JIT/PE/runtime/out',*[hashlib.sha256(b).hexdigest() for b in (dll.read_bytes(),dll.with_name('RyuPy.Runtime.dll').read_bytes(),app.stdout)])
