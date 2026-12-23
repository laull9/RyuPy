"""普通Legacy星号真实初始化代际与回入公开写：不修改产品/原样入口。"""
from pathlib import Path
import hashlib,os,shutil,subprocess,tempfile,sys
from gate import run

cli,cp39,cp312,inspector=map(lambda p:Path(p).resolve(),sys.argv[1:])
for cp,ver in [(cp39,'3.9.25'),(cp312,'3.12.13')]:
    assert subprocess.check_output([cp,'-V']).strip()==b'Python '+ver.encode()
for kind in ('retry','reentry'):
    with tempfile.TemporaryDirectory(prefix='ryu-flow-lifetime-') as td:
        w=Path(td);src=w/'src';src.mkdir();entry=src/'entry.py'
        if kind=='retry':
            (src/'counter.py').write_text("""history=[]
def remember(item):
    history.append(item)
    if len(history)==1: raise ValueError("retry")
""")
            (src/'lifetime.py').write_text("""from counter import remember as _remember
if False:
    number=2
    payload=[3]
else:
    number=4
    payload=[5]
_remember(payload)
""")
            entry.write_text("""import sys
from counter import history
try:
    import lifetime as failed
except ValueError:
    print("failed", "lifetime" in sys.modules, len(history))
from lifetime import *
import lifetime as loaded
print("retried",len(history),history[0] is history[1],payload is history[1],loaded is sys.modules["lifetime"],number)
""")
        else:
            (src/'lifetime.py').write_text("""import sys as _sys
_mine=_sys.modules[__name__]
_mine.second=17
print("early",_mine.second)
if True:
    first=1
    second=2
else:
    first=3
    second=4
""")
            entry.write_text("from lifetime import *\nprint('target',first,second)\n")
        cp=[run([p,'-BS',entry],src) for p in (cp39,cp312)]
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(kind,cp)
        print('CP_LIFETIME',kind,cp[0],flush=True)
        jit=run([cli,'--native','run',entry],src)
        print('JIT_LIFETIME',kind,jit,flush=True)
        if kind=='retry':
            assert jit==cp[0],(kind,jit,cp[0])
        else:
            assert jit[0]!=0 and jit[1]==b'early 17\n' and b'legacy star import: unverified flow source or owner' in jit[2],(kind,jit)
        output=w/'out';b=run([cli,'--native','build',entry,'--onefile','-o',output],src)
        print('BUILD_LIFETIME',kind,b[0],b[2].decode(errors='replace'),flush=True)
        assert b[0]==0 and list(output.rglob('*.ilc.rsp')),(kind,b)
        pe,=[v for v in (output/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
        for product in (src/'__pycache__/entry/internal/entry.dll',pe):
            inspected=run(['dotnet',inspector,product],w)
            assert inspected[0]==0 and not inspected[2],inspected
            rows=inspected[1].decode().splitlines()
            assert {r.split()[1] for r in rows if r.startswith('OPEN ')}=={'lifetime'} and any(r.startswith('IMPORT ') for r in rows),rows
            print('PE_LIFETIME',kind,rows,flush=True)
        assert not [f for f in (output/'entry.dist').rglob('*') if f.is_file() and (f.suffix in ('.py','.pyc') or 'libpython' in f.name.lower())]
        moved=w/'搬迁';moved.mkdir();app=moved/'app';shutil.move(output/'entry.onefile/entry',app)
        shutil.rmtree(src);shutil.rmtree(output)
        empty=w/'empty';empty.mkdir()
        v=run([app],empty,dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace')))
        if kind=='retry':assert v==cp[0],(kind,v,cp[0])
        else:assert v[0]!=0 and v[1]==b'early 17\n' and b'legacy star import: unverified flow source or owner' in v[2],(kind,v)
        traces=[p.read_bytes().lower() for p in w.glob('trace.*')]
        assert sum(b'transferring control:' in p for p in traces)>=2 and not any(word in t for t in traces for word in (b'libcoreclr',b'libhostfxr',b'libpython',b'ryupy.cpython'))
        print('MOVED_LIFETIME',kind,v,hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
