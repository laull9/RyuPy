"""隔离归档：合法站点后的真实列表越界与重试；对照取同次 CPython，不修改产品或第三方文件。"""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess as sp
import tempfile
import sys

ENTRY = """import sys
try:
    import yard
    print("initial", yard.label, yard.basis._link is yard.view.saved, yard._link is yard.view._link)
except IndexError:
    print("failed", "yard" in sys.modules, "yard.basis" in sys.modules, "yard.view" in sys.modules)
    issuer = sys.modules["yard.basis"]
    saved = issuer._link
    keys = list(issuer.__dict__)
    old_reader = None
    if "yard.view" in sys.modules:
        old_reader = sys.modules["yard.view"]
    issuer._link = [7]
    issuer.label = "new"
    print("source", keys == list(issuer.__dict__), saved, issuer.label)
    import yard
    receiver = sys.modules["yard.view"]
    print("same", issuer is sys.modules["yard.basis"], receiver is old_reader)
    print("links", "basis" in yard.__dict__, "view" in yard.__dict__)
    print("bindings", yard._link is issuer._link, receiver._link is saved, receiver._link is issuer._link)
    print("two stars", yard.label, receiver.label, issuer.label, yard.saved is receiver.saved, yard.saved is saved)
    print("old", saved, "new", issuer._link)
print("ordered", [k for k in yard.__dict__ if k == "_link" or not k.startswith("_")])
"""
OWNER = "from .basis import _link\nfrom .basis import *\nfrom .view import *\n"
READER = "from . import _link\nfrom .basis import *\nsaved = _link\n"
BASIS = "_link = []\nlabel = 'old'\n"
FAULT = "_link[0]\n"
def write(root, fault):
    (root/'yard').mkdir(parents=True)
    files={'main.py':ENTRY,'yard/__init__.py':OWNER+(FAULT if fault=='owner' else ''),
           'yard/basis.py':BASIS,'yard/view.py':READER+(FAULT if fault=='reader' else '')}
    for name,body in files.items():
        (root/name).write_text(body)
    return hashlib.sha256(repr(files).encode()).hexdigest()


def verify(kind,stderr):
    seen=[]
    tags={}
    for line in stderr.decode().splitlines():
        mark,event,name,*fields=line.split()
        assert mark=='WR' and len(fields)==8,line
        ident,dct,cached,key,label,saved,basis,view=map(int,fields)
        assert ident and dct and ident!=dct and cached==int(event!='drop')
        seen.append((event,name,ident,dct,key,label,saved,basis,view))
        assert tags.setdefault(ident,(name,dct))==(name,dct)
    O,I,R='yard','yard.basis','yard.view'
    expected=[('enter',O),('enter',I),('suspended',O),('done',I),('enter',R),('suspended',O),
              ('drop' if kind=='reader' else 'done',R),('done' if kind=='control' else 'drop',O)]
    if kind!='control':
        expected+=[('enter',O)]
        if kind=='reader':
            expected+=[('enter',R),('suspended',O),('done',R)]
        expected+=[('done',O)]
    assert [(s[0],s[1]) for s in seen]==expected,seen
    o,i,r=seen[0][2],seen[1][2],seen[4][2]
    assert seen[3][2]==i and seen[6][2]==r and seen[2][2]==seen[5][2]==seen[7][2]==o
    key,label=seen[3][4:6]
    assert key and label and key!=label and seen[5][4:]==(key,label,0,i,0)
    assert seen[6][4:]==(key,label,key,0,0)
    assert seen[7][4:]==(key,label,0 if kind=='reader' else key,i,0 if kind=='reader' else r)
    if kind!='control':
        assert seen[8][2]==seen[-1][2]!=o and seen[8][3]!=seen[0][3]
        fresh=seen[-1][4]
        assert fresh and fresh!=key and not seen[-1][7]
        if kind=='reader':
            current=seen[-1][5]
            assert current and current!=label and seen[9][2]==seen[11][2]!=r and seen[9][3]!=seen[4][3]
            assert seen[10][2:4]==seen[8][2:4] and seen[10][4:]==(fresh,current,0,0,0)
            assert seen[11][4:]==(fresh,current,fresh,0,0)
            assert seen[-1][4:]==(fresh,current,fresh,0,seen[9][2])
        else:
            assert seen[-1][4:]==(fresh,label,key,0,0)
    assert len(tags)==len({v[1] for v in tags.values()})==len([s for s in seen if s[0]=='enter'])

def negative(cli,root,cmd,env):
    for i,(owner,reader) in enumerate([
        (FAULT+OWNER,READER),
        (OWNER.replace('from .basis import *',FAULT+'from .basis import *'),READER),
        (OWNER.replace('from .view import *',FAULT+'from .view import *'),READER),
        (OWNER,FAULT+READER),
        (OWNER,READER.replace('from .basis import *',FAULT+'from .basis import *')),
        (OWNER,READER.replace('saved =',FAULT+'saved =')),
        (OWNER+FAULT,READER+FAULT),
        (OWNER,READER+'_link[1]\n'),
        (OWNER,READER+'saved[0]\n'),
        (OWNER+FAULT+FAULT,READER),
    ]):
        src=root/('bad'+str(i))
        write(src,'control')
        (src/'yard/__init__.py').write_text(owner)
        (src/'yard/view.py').write_text(reader)
        out=src/'out'
        out.mkdir()
        trial=[*cmd[:-3],src/'main.py','-o',out]
        assert trial[0]==cli
        r=sp.run(trial,cwd=root,capture_output=True,env=env,timeout=90)
        print('bad',i,r.returncode,r.stderr.decode().splitlines()[:1],flush=True)
        assert r.returncode==1 and b'E0100' in r.stderr and '不授权子模块发现'.encode() in r.stderr
        assert not (out/'main').exists()

def exercise(cli,kind):
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td)
        src=wd/'src'
        source=write(src,kind)
        env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_', 'PYTHON'))}
        cp=sp.run([sys.executable,'-EBS',src/'main.py'],capture_output=True,cwd=wd,env=env,timeout=20)
        print('CP',kind,sys.version.split()[0],source,cp.returncode,cp.stdout.decode(),cp.stderr.decode(),flush=True)
        assert cp.returncode==0 and not cp.stderr and cp.stdout.startswith(b'initial' if kind=='control' else b'failed')
        if cli is None:return
        out=wd/'out'
        out.mkdir()
        cmd=[cli,'--native','--experimental-package-globals','--instance-module','yard',
             '--experimental-instance-star-plan','yard.basis,yard.view:_link','build',src/'main.py','-o',out]
        r=sp.run(cmd,cwd=wd,capture_output=True,env=env,timeout=90)
        if sys.argv[2]=='current' and kind!='control':
            print('before tail grant',kind,r.returncode,r.stderr.decode(),flush=True)
            assert r.returncode==1 and b'E0100' in r.stderr and '不授权子模块发现'.encode() in r.stderr
            assert not (out/'main').exists()
            return
        assert r.returncode==0,(kind,'build',r.stdout,r.stderr)
        moved=wd/'中文 路径'
        out.rename(moved)
        shutil.rmtree(src)
        dll=(moved/'internal/main.dll').read_bytes()
        assert all(k+b'\0' in dll for k in [b'BindWarmIssuer',b'ImportWarmIssuer',b'ReadOrderedParent',b'ImportOrderedInstanceStar'])
        assert not any(p.suffix in ('.py','.pyc') or 'libpython' in p.name.lower() or p.name=='ryupy-cpython.json' for p in moved.rglob('*'))
        app=sp.run([moved/'main'],cwd=moved,capture_output=True,env=dict(env,PATH='',PYTHONHOME='/missing',PYTHONPATH='/missing'),timeout=20)
        print('JIT',kind,hashlib.sha256(dll).hexdigest(),hashlib.sha256((moved/'internal/RyuPy.Runtime.dll').read_bytes()).hexdigest(),app.returncode,app.stdout.decode(),app.stderr.decode(),flush=True)
        assert app.returncode==0 and app.stdout==cp.stdout and not app.stderr,(kind,app)
        if sys.argv[2]=='current':return
        probe=sp.run([moved/'main'],cwd=moved,capture_output=True,
                     env=dict(env,PATH='',PYTHONHOME='/missing',PYTHONPATH='/missing',
                              RYUPY_TEST_RETRY_KEYS='_link,label,saved,basis,view'),timeout=20)
        print('observe',kind,probe.returncode,probe.stderr.decode(),flush=True)
        assert probe.returncode==0 and probe.stdout==app.stdout,(kind,probe)
        verify(kind,probe.stderr)
        if kind=='control':
            negative(cli,wd,cmd,env)
if __name__=='__main__':
    assert __debug__ and sys.version_info[:3] in [(3,9,25),(3,12,13)]
    assert len(sys.argv)==1 or len(sys.argv)==3 and sys.argv[2] in ('current','trial')
    cli=Path(sys.argv[1]).resolve(strict=True) if len(sys.argv)>1 else None
    for kind in ('control','reader','owner'):
        exercise(cli,kind)
