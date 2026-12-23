"""真实普通隐藏键、新旧收据模式、保留协议与原样锁定入口。"""
from pathlib import Path
import argparse,hashlib,io,shutil,subprocess,tarfile,tempfile,urllib.request
REPO=Path(__file__).resolve().parents[3]
def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def frozen(w):
    row,=[v.split('\t') for v in (REPO/'tests/projects/lock.tsv').read_text().splitlines() if v.startswith('pyparsing\t')]
    raw=urllib.request.urlopen(row[4],timeout=60).read();assert hashlib.sha256(raw).hexdigest()==row[3]
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:t.extractall(w,filter='data')
    src=w/('pyparsing-'+row[1])
    (src/'entry.py').write_bytes((REPO/'tests/projects/entries/pyparsing_sample.py').read_bytes())
    print('LOCKED',row[3],hashlib.sha256((src/'entry.py').read_bytes()).hexdigest(),flush=True)
    return src
def fixture(w,case):
    phase=REPO/'tests/e2e/phase2'
    src=w/'src';src.mkdir();(src/'fixtures').mkdir()
    shutil.copy2(phase/'fixtures/__init__.py',src/'fixtures/__init__.py')
    shutil.copytree(phase/'fixtures'/case,src/'fixtures'/case)
    shutil.copy2(phase/f'm2_7_{case}.py',src/'entry.py')
    return src
def local(w,case):
    src=w/'src';src.mkdir();entry=src/'entry.py'
    if case=='retry':
        (src/'counter.py').write_text("history=[]\ndef remember(item):\n history.append(item)\n if len(history)==1: raise ValueError('retry')\n")
        (src/'proof.py').write_text("from counter import remember as _remember\n__ordinary_state__=8\nif False:\n number=2\n payload=[3]\nelse:\n number=4\n payload=[5]\n_remember(payload)\n")
        entry.write_text("""import sys
from counter import history
try:
    import proof as failed
except ValueError:
    print("failed", "proof" in sys.modules, len(history))
from proof import *
import proof as loaded
print("retry",len(history),history[0] is history[1],payload is history[1],loaded is sys.modules["proof"],number,loaded.__ordinary_state__)
""")
    elif case in ('old_dir','new_dir'):
        hidden='__ordinary_hidden__=9\n' if case=='new_dir' else ''
        (src/'proof.py').write_text(hidden+"if True: a=1\nelse: a=2\n")
        entry.write_text("import proof\nproof.__dir__=lambda: []\nprint('set dir')\nfrom proof import *\nprint('target',a)\n")
    else:
        key=case.removeprefix('reserved_');key='__'+key+'__'
        v={"__all__":"['a']","__dir__":"_missing","__getattr__":"_missing","__path__":"[]","__name__":"'hidden_name'","__spec__":"None","__builtins__":"{}","__dict__":"None"}[key]
        (src/'proof.py').write_text("def _missing(key=None): raise AttributeError(key)\nif True:\n a=1\n "+key+"="+v+"\nelse:\n a=2\n "+key+"="+v+"\n")
        entry.write_text("from proof import *\nprint(a)\n")
    return src
def main():
    p=argparse.ArgumentParser()
    for key in ('cli','cp39','cp312','pe'):p.add_argument(key,type=Path)
    p.add_argument('--old',action='store_true');a=p.parse_args()
    cli=a.cli.resolve();pe=a.pe.resolve();cp=[a.cp39.resolve(),a.cp312.resolve()]
    for exe,ver in zip(cp,('3.9.25','3.12.13')):
        assert subprocess.check_output([exe,'-V']).strip()==b'Python '+ver.encode()
    for case in ('star_hidden','star_hidden_mixed','retry','old_dir','new_dir','reserved_all','reserved_getattr','reserved_dir','reserved_path','reserved_spec','reserved_name','reserved_dict','reserved_builtins','original'):
        with tempfile.TemporaryDirectory(prefix='ryu-hidden-flow-') as td:
            w=Path(td);src=frozen(w) if case=='original' else fixture(w,case) if case.startswith('star_') else local(w,case)
            e=src/'entry.py';out=[run([exe,'-BS',e],src) for exe in cp]
            assert out[0]==out[1] and out[0][0]==0 and not out[0][2],(case,out)
            expected=out[0]
            print('CP_HIDDEN',case,expected,flush=True)
            static=case.startswith('reserved_') or case=='original' or (a.old and case!='old_dir')
            runtime_negative=case=='new_dir' and not a.old
            jit=run([cli,'--native','run',e],src)
            print('JIT_HIDDEN',case,jit,flush=True)
            if static:
                assert jit[0]!=0 and b'from ... import *' in jit[2],(case,jit)
            elif runtime_negative:
                assert jit==(1,b'set dir\n',b'NotImplementedError: legacy star import: hidden flow module protocol changed\n'),(case,jit)
            else:assert jit==expected,(case,jit,expected)
            b=w/'out';build=run([cli,'--native','build',e,'--onefile','-o',b],src)
            print('BUILD_HIDDEN',case,build[0],build[2].decode(errors='replace'),flush=True)
            if static:
                assert build[0]!=0 and b'from ... import *' in build[2] and not list(b.rglob('*.ilc.rsp')),(case,build)
                continue
            assert build[0]==0 and list(b.rglob('*.ilc.rsp')),(case,build)
            product,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
            hidden={'star_hidden':{'fixtures.star_hidden.beacon','fixtures.star_hidden.relay'},'star_hidden_mixed':{'fixtures.star_hidden_mixed.state','fixtures.star_hidden_mixed.relay'},'retry':{'proof'},'new_dir':{'proof'},'old_dir':set()}[case]
            old={'star_hidden':set(),'star_hidden_mixed':{'fixtures.star_hidden_mixed.old'},'retry':set(),'new_dir':set(),'old_dir':{'proof'}}[case]
            for artifact in (src/'__pycache__/entry/internal/entry.dll',product):
                z=run(['dotnet',pe,artifact],w);assert z[0]==0 and not z[2],z
                rows=z[1].decode().splitlines()
                assert {r.split()[1] for r in rows if r.startswith('OPEN_HIDDEN ')}==hidden and {r.split()[1] for r in rows if r.startswith('OPEN ')}==old,rows
                assert bool(hidden)==any(r.startswith('IMPORT_HIDDEN ') for r in rows) and bool(old)==any(r.startswith('IMPORT ') for r in rows),rows
                direct_writes={r.split()[1] for r in rows if r.startswith('RECORD ')}
                init_methods={r.split()[1]:r.split()[2] for r in rows if r.startswith(('OPEN ','OPEN_HIDDEN '))}
                import_methods={r.split()[3] for r in rows if r.startswith(('IMPORT ','IMPORT_HIDDEN '))}
                # 纯重导出由实际 ImportStar → target.SetAttr 记录，不生成直接全局写调用。
                # 必须来自同一个真登记初始化器；运行时逐键收据与实际输出仍是独立门。
                from_import={owner for owner,method in init_methods.items() if method in import_methods}
                assert hidden|old <= direct_writes|from_import,rows
                edge_set={(r.split()[0],r.split()[1],r.split()[2]) for r in rows if r.startswith(('IMPORT ','IMPORT_HIDDEN '))}
                expect={
                    'star_hidden':{('IMPORT_HIDDEN','__main__','fixtures.star_hidden.relay'),('IMPORT_HIDDEN','__main__','fixtures.star_hidden.beacon'),('IMPORT_HIDDEN','fixtures.star_hidden.relay','fixtures.star_hidden.beacon')},
                    'star_hidden_mixed':{('IMPORT_HIDDEN','__main__','fixtures.star_hidden_mixed.relay'),('IMPORT','fixtures.star_hidden_mixed.relay','fixtures.star_hidden_mixed.old'),('IMPORT_HIDDEN','fixtures.star_hidden_mixed.relay','fixtures.star_hidden_mixed.state')},
                    'retry':{('IMPORT_HIDDEN','__main__','proof')},
                    'old_dir':{('IMPORT','__main__','proof')},
                    'new_dir':{('IMPORT_HIDDEN','__main__','proof')},
                }[case]
                assert edge_set==expect,(case,edge_set,expect)
                print('ACTUAL_PE_HIDDEN',case,rows,flush=True)
            assert not [f for f in (b/'entry.dist').rglob('*') if f.is_file() and (f.suffix in ('.py','.pyc') or 'libpython' in f.name.lower())]
            moved=w/'搬迁';moved.mkdir();app=moved/'app';shutil.move(b/'entry.onefile/entry',app);shutil.rmtree(src);shutil.rmtree(b)
            blank=w/'blank';blank.mkdir()
            v=run([app],blank,dict(PATH='',HOME=str(blank),TMPDIR=str(blank),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace')))
            if runtime_negative:assert v==jit,(case,v,jit)
            else:assert v==expected,(case,v,expected)
            traces=[p.read_bytes().lower() for p in w.glob('trace.*')]
            assert sum(b'transferring control:' in p for p in traces)>=2 and not any(word in t for t in traces for word in (b'libcoreclr',b'libhostfxr',b'libpython',b'ryupy.cpython'))
            print('MOVED_HIDDEN',case,v,hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
