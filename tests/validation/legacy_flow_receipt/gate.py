"""真实普通控制流星号：双版 CP、旧拒绝、新 JIT / ILC / 移走输入。原锁定项目另计。"""
import argparse, hashlib, io, os, pathlib, shutil, subprocess, tarfile, tempfile, urllib.request
P=pathlib.Path
REPO=P(__file__).resolve().parents[3]
def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def pinned(root):
    row,=[v.split('\t') for v in (REPO/'tests/projects/lock.tsv').read_text().splitlines() if v.startswith('pyparsing\t')]
    archive=urllib.request.urlopen(row[4],timeout=60).read()
    assert hashlib.sha256(archive).hexdigest()==row[3]
    with tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz') as t:
        t.extractall(root,filter='data')
    src=root/('pyparsing-'+row[1])
    (src/'entry.py').write_bytes((REPO/'tests/projects/entries/pyparsing_sample.py').read_bytes())
    print('LOCKED_SOURCE',row[3],hashlib.sha256((src/'entry.py').read_bytes()).hexdigest(),flush=True)
    return src
def fixture(root,name):
    phase=REPO/'tests/e2e/phase2'
    src=root/'src';src.mkdir()
    (src/'entry.py').write_bytes((phase/f'm2_7_{name}.py').read_bytes())
    (src/'fixtures').mkdir()
    shutil.copy2(phase/'fixtures/__init__.py',src/'fixtures/__init__.py')
    shutil.copytree(phase/'fixtures'/name,src/'fixtures'/name)
    return src
def negative(root,kind):
    src=root/'src';src.mkdir()
    (src/'entry.py').write_text('from proof import *\nprint(a,b)\n')
    if kind=='order':
        text='if True:\n a=1\n b=2\nelse:\n b=3\n a=4\n'
    elif kind=='all':
        text='a=1\nb=2\nif True: __all__=["a","b"]\n'
    else:
        text='if True:\n a=1\n b=2\nelse:\n a=3\n b=4\n'
    if kind=='symlink':
        rival=src/'actual.py';rival.write_text(text);(src/'proof.py').symlink_to(rival.name)
    else:(src/'proof.py').write_text(text)
    return src
def overlap(root,kind):
    src=root/'src';src.mkdir();box=src/'box';box.mkdir()
    (src/'entry.py').write_text("from box.consumer import result\nprint(result)\n")
    (box/'__init__.py').write_text('')
    (box/'oldleaf.py').write_text('import re\n')
    mixed=kind=='flow_overlap'
    (box/'consumer.py').write_text('''import re
from .oldleaf import *
'''+('from .newleaf import *\n' if mixed else '')+'''def probe():
    try:
        re.compile("[")
    except re.error:
        return "caught"
result=probe()
'''+('result += str(token)\n' if mixed else ''))
    if mixed:(box/'newleaf.py').write_text('if True: token=1\nelse: token=2\n')
    return src
def main():
    p=argparse.ArgumentParser()
    p.add_argument('cli',type=P);p.add_argument('cp39',type=P);p.add_argument('cp312',type=P)
    p.add_argument('inspector',type=P);p.add_argument('--old',action='store_true');p.add_argument('--only',action='append');a=p.parse_args()
    cli=a.cli.resolve();cp=[a.cp39.resolve(),a.cp312.resolve()];inspector=a.inspector.resolve()
    for interpreter,ver in zip(cp,('3.9.25','3.12.13')):
        assert subprocess.check_output([interpreter,'-V']).strip()==b'Python '+ver.encode()
    for case in a.only or ('star_flow','star_flow_chain','order','all','symlink','overlap_plain','flow_overlap','original'):
        with tempfile.TemporaryDirectory(prefix='ryupy-flow-star-') as td:
            root=P(td);src=pinned(root) if case=='original' else fixture(root,case) if case.startswith('star_') else overlap(root,case) if case.endswith('overlap') or case=='overlap_plain' else negative(root,case)
            entry=src/'entry.py';outputs=[run([v,'-BS',entry],src) for v in cp]
            assert outputs[0]==outputs[1] and outputs[0][0]==0 and not outputs[0][2],(case,outputs)
            expected=outputs[0];reject=(a.old and case.startswith('star_')) or case in ('order','all','symlink','flow_overlap','original')
            print('CP',case,expected,flush=True)
            jit=run([cli,'--native','run',entry],src)
            print('JIT',case,jit,flush=True)
            if reject:
                assert jit[0]!=0 and b'from ... import *' in jit[2],(case,jit)
            else:
                assert jit==expected,(case,jit,expected)
            b=root/'build';build=run([cli,'--native','build',entry,'--onefile','-o',b],src)
            print('BUILD',case,build[0],build[2].decode(errors='replace'),flush=True)
            if reject:
                assert build[0]!=0 and b'from ... import *' in build[2] and not list(b.rglob('*.ilc.rsp')),(case,build)
                continue
            assert build[0]==0 and list(b.rglob('*.ilc.rsp')),(case,build)
            pe,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
            expected_owners={'fixtures.star_flow.branch'} if case=='star_flow' else {'fixtures.star_flow_chain.leaf','fixtures.star_flow_chain.outer'} if case=='star_flow_chain' else set()
            for product in (src/'__pycache__/entry/internal/entry.dll',pe):
                z=run(['dotnet',inspector,product],root);assert z[0]==0 and not z[2],z
                rows=z[1].decode().splitlines();opens={l.split()[1] for l in rows if l.startswith('OPEN ')}
                assert opens==expected_owners,rows
                if expected_owners:assert sum(l.startswith('IMPORT ') for l in rows)>=2 and expected_owners <= {l.split()[1] for l in rows if l.startswith('RECORD ')},rows
                else:assert not rows,rows
                print('ACTUAL_PE',case,rows,flush=True)
            assert not [f for f in (b/'entry.dist').rglob('*') if f.is_file() and (f.suffix in ('.py','.pyc') or 'libpython' in f.name.lower())]
            relocated=root/'搬迁';relocated.mkdir();app=relocated/'app';shutil.move(b/'entry.onefile/entry',app)
            shutil.rmtree(src);shutil.rmtree(b)
            blank=root/'empty';blank.mkdir()
            v=run([app],blank,dict(PATH='',HOME=str(blank),TMPDIR=str(blank),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(root/'trace')))
            assert v==expected,(case,v,expected)
            trace=[p.read_bytes().lower() for p in root.glob('trace.*')]
            assert sum(b'transferring control:' in p for p in trace)>=2 and not any(t in v for v in trace for t in (b'libcoreclr',b'libhostfxr',b'libpython',b'ryupy.cpython')) and not list(blank.iterdir())
            print('MOVED',case,v,hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
