"""默认原生路径的真实普通项目对照；旧缺陷和旧拒绝均按实记录，不把试点开关带入。"""
from pathlib import Path,PurePosixPath
import argparse,hashlib,io,os,shutil,subprocess,tarfile,tempfile,urllib.request

def pinned(repo,name,target):
    row,=[s.split('\t') for s in (repo/'tests/projects/lock.tsv').read_text().splitlines() if s.startswith(name+'\t')]
    data=urllib.request.urlopen(row[4],timeout=60).read();assert hashlib.sha256(data).hexdigest()==row[3]
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as t:
        hit,=[m for m in t if m.isfile() and m.name.endswith('/'+name+'/__init__.py')]; at=PurePosixPath(hit.name).parent
        for m in t.getmembers():
            p=PurePosixPath(m.name)
            if not(m.isfile() and p.is_relative_to(at)):continue
            tail=p.relative_to(at);assert '..' not in tail.parts and not tail.is_absolute()
            out=target/name/tail;out.parent.mkdir(exist_ok=True,parents=True);out.write_bytes(t.extractfile(m).read())
    (target/'entry.py').write_bytes((repo/'tests/projects/entries'/(name+'_sample.py')).read_bytes())
    print('LOCKED_ORIGINAL',name,row[3],flush=True)

def run(argv,cwd,env=None):
    p=subprocess.run(list(map(str,argv)),cwd=cwd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ('cli','cp39','cp312'):ap.add_argument(n,type=Path)
    ap.add_argument('--correct',action='append',choices=('alias','warm','phase'),default=[])
    ap.add_argument('--pe',type=Path);ap.add_argument('--only',action='append');
    ap.add_argument('--onefile',action='store_true');a=ap.parse_args()
    repo=Path(__file__).resolve().parents[3];cli=a.cli.resolve();refs=[a.cp39.resolve(),a.cp312.resolve()]
    cases={'alias':'native_module_object_graph','warm':'native_resolved_fromlist_retry','warm_package':'native_default_warm_package','competing':'native_default_warm_package','phase':'native_default_fromlist_order','hold':'native_module_object_retry','sortedcontainers':None,'tomli':None}
    for case,fixture in cases.items():
        if a.only and case not in a.only:continue
        with tempfile.TemporaryDirectory(prefix='ryu-default-') as tmp:
            root=Path(tmp);src=root/'source'
            if fixture:shutil.copytree(repo/'tests/fixtures'/fixture,src,ignore=shutil.ignore_patterns('__pycache__'))
            else:src.mkdir();pinned(repo,case,src)
            if case=='competing':(src/'cairn/node.py').write_text('unrelated=0\n')
            entry=src/'entry.py';py=[run([p,'-BS',entry],root) for p in refs]
            assert py[0]==py[1] and py[0][0]==0 and not py[0][2] and py[0][1],(case,py)
            expected=py[0]
            condition='warm' if case=='warm_package' else case
            if condition not in a.correct:
                if case=='alias':expected=(0,expected[1].replace(b'True True False None',b"True False True <module 'saffron.branch'>"),b'')
                if case=='warm':expected=(0,expected[1].removesuffix(b'False True\n')+b'True True\n',b'')
                if case in ('warm_package','competing'):expected=(0,expected[1].replace(b'2 True False',b'2 True True'),b'')
                if case=='phase':expected=(0,expected[1].replace(b'False True True True',b'True False False True'),b'')
            if condition in ('alias','warm','phase'):assert (expected==py[0])==(condition in a.correct)
            for selector in ([],['--native']):
                got=run([cli,*selector,'run',entry],root)
                if case=='hold':assert got[0]!=0 and not got[1] and b'E0100' in got[2],(case,got)
                else:assert got==expected,(case,py[0],got)
            def inspect(path):
                if not a.pe or case not in ('warm','warm_package','competing'):return
                rc,out,err=run(['dotnet',a.pe.resolve(),path],root);assert rc==0 and not err,(case,rc,out,err)
                key=b'tundra tundra.ice' if case=='warm' else b'cairn cairn.node'
                assert (key in out.splitlines())==(case!='competing'),(case,key,out)
                print('DEFAULT_SOURCE_PE',case,key.decode(),'signed' if case!='competing' else 'unproved',flush=True)
            if case!='hold' and a.pe:inspect(src/'__pycache__'/'entry'/'internal'/'entry.dll')
            print('DEFAULT_JIT',case,'old refusal' if case=='hold' else ('matches' if expected==py[0] else 'known wrong'),flush=True)
            if not a.onefile:continue
            build=root/'build';pub=run([cli,'build',entry,'--onefile','-o',build],root)
            if case=='hold':
                assert pub[0]!=0 and b'E0100' in pub[2] and not list(build.rglob('*.ilc.rsp')),pub
                print('DEFAULT_ONEFILE',case,'early E0100 (no binary)',flush=True);continue
            assert pub[0]==0 and list(build.rglob('*.ilc.rsp')),(case,pub)
            if a.pe:
                images=[p for p in (build/'entry.build').rglob('entry.dll') if p.parent.name.startswith('attempt-')]
                assert len(images)==1,(case,images)
                inspect(images[0])
            for p in (build/'entry.dist').rglob('*'):
                assert not p.is_file() or (p.suffix not in ('.py','.pyc') and 'libpython' not in p.name.lower()),p
            target=root/'搬迁';target.mkdir();app=target/'app';shutil.move(build/'entry.onefile/entry',app);shutil.rmtree(build);shutil.rmtree(src)
            empty=root/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),DOTNET_ROOT='/missing',PYTHONHOME='/missing',PYTHONPATH='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(root/'loader'))
            got=run([app],empty,env);assert got==expected,(case,expected,got)
            logs=[p.read_bytes().lower() for p in root.glob('loader.*')]
            assert sum(b'transferring control:' in x for x in logs)>=2 and not any(v in x for x in logs for v in (b'libcoreclr',b'libpython',b'libhostfxr',b'ryupy.cpython'))
            assert not list(empty.iterdir())
            print('DEFAULT_ONEFILE',case,'matches' if expected==py[0] else 'known wrong',hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
