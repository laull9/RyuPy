"""按原对象准备、按次序绑定：真实双 CP、原生 JIT、实际 PE 与搬迁 OneFile 对照。"""
import argparse, collections, hashlib, importlib.util, os, shutil, tempfile
from pathlib import Path
spec=importlib.util.spec_from_file_location('location_oracle',Path(__file__).with_name('location_oracle.py'))
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
run,pinned=helpers.run,helpers.pinned

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ('cli','cp39','cp312','inspector'):ap.add_argument(n,type=Path)
    ap.add_argument('--old',action='store_true');ap.add_argument('--onefile',action='store_true')
    ap.add_argument('--only',action='append');args=ap.parse_args()
    root=Path(__file__).resolve().parents[3];cli=args.cli.resolve();refs=[args.cp39.resolve(),args.cp312.resolve()]
    def inspect(case,pe,work):
        inspected=run(['dotnet',args.inspector.resolve(),pe],work);assert inspected[0]==0 and not inspected[2],(case,inspected)
        ops=collections.Counter(line.split()[0] for line in inspected[1].splitlines())
        expected={'phases':3,'order':1,'shadow':1,'search_path':1,'missing_name':2,'competition':0,'relative_guard':0}
        if case in expected:
            count=0 if args.old else expected[case]
            assert ops[b'PREP']==count and ops[b'READ']==count*2 and bool(ops[b'SEAL'])==bool(count),(case,ops,inspected)
        elif case in ('colorama','wcwidth'):
            p,r,s = (0,0,0) if args.old else {'colorama':(1,3,1),'wcwidth':(1,2,2)}[case]
            assert (ops[b'PREP'],ops[b'READ'],ops[b'SEAL'])==(p,r,s),(case,ops,inspected)
        elif args.old:assert not ops,(case,ops)
        return dict(ops)
    for case in ('phases','order','shadow','search_path','missing_name','competition','relative_guard','sortedcontainers','tomli','colorama','wcwidth'):
        if args.only and case not in args.only:continue
        with tempfile.TemporaryDirectory(prefix='ryu-named-phase-') as tmp:
            work=Path(tmp);src=work/'source'
            if case in ('sortedcontainers','tomli','colorama','wcwidth'):src.mkdir();pinned(root,case,src)
            else:
                fixture='phases' if case=='competition' else case
                shutil.copytree(root/'tests/fixtures'/('native_default_fromlist_'+fixture),src,ignore=shutil.ignore_patterns('__pycache__'))
            if case=='competition':(src/'paddle/unit').mkdir()
            entry=src/'entry.py';a,b=[run([py,'-BS',entry],work) for py in refs]
            assert a==b and a[0]==0 and a[1] and not a[2],(case,a,b)
            expected=a
            if case=='relative_guard':
                assert a[1]==b"('relocated', 2)\n"
                expected=(0,b"('actual', 2)\n",b'')
            if (args.old and case=='phases') or case=='competition':
                expected=(0,a[1].replace(b'sentinel sentinel 1 False',b'old sentinel 1 False').replace(b'patch2 True 2 patch2',b'patch1 True 2 patch2'),b'')
            if args.old and case=='order':expected=(0,a[1].replace(b'False True True True',b'True False False True'),b'')
            if args.old and case=='missing_name':expected=(0,a[1].replace(b'mutated visible False',b'old visible False'),b'')
            orig=run([cli,'run',entry],work);assert orig==expected,(case,a,expected,orig)
            pe=src/'__pycache__/entry/internal/entry.dll';jitops=inspect(case,pe,work)
            print('NAMED_JIT',case,'CP',a,'NATIVE',orig,'OPS',jitops,flush=True)
            if not args.onefile:continue
            build=work/'out';pub=run([cli,'build',entry,'--onefile','-o',build],work)
            assert pub[0]==0 and list(build.rglob('*.ilc.rsp')),(case,pub)
            dll,=[p for p in (build/'entry.build').rglob('entry.dll') if p.parent.name.startswith('attempt-')]
            aotops=inspect(case,dll,work)
            assert not [p for p in (build/'entry.dist').rglob('*') if p.is_file() and (p.suffix in ('.py','.pyc') or 'libpython' in p.name.lower())]
            moved=work/'搬迁';moved.mkdir();app=moved/'app';shutil.move(build/'entry.onefile/entry',app);shutil.rmtree(build);shutil.rmtree(src)
            clean=work/'empty';clean.mkdir();env=dict(PATH='',HOME=str(clean),TMPDIR=str(clean),DOTNET_ROOT='/missing',PYTHONHOME='/missing',PYTHONPATH='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(work/'loader'))
            got=run([app],clean,env)
            assert got==expected,(case,expected,got)
            trace=[p.read_bytes().lower() for p in work.glob('loader.*')]
            assert sum(b'transferring control:' in x for x in trace)>=2 and not any(s in x for s in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython') for x in trace)
            assert not list(clean.iterdir())
            print('NAMED_ONEFILE',case,'CP',a,'NATIVE',got,'OPS',aotops,'SHA256',hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
