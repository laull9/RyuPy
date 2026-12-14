"""Guard-only Linux CLI JIT. A retained typing mismatch is NOT a positive."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

w, out = map(Path,sys.argv[1:])
lab = w/'lab'
base = runpy.run_path(str(lab/'verify.py'))
more = runpy.run_path(str(lab/'additional.py'))
extra = runpy.run_path(str(lab/'cases.py'))
run,clean = base['run'],base['clean']
dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


cases = {k:extra['EXTRA_CASES'][k] for k in ('wrapper','hashprior','supzero','supins','rebind')}
cp = {k:extra['EXTRA_EXPECTED'][k] for k in cases}
cases['aliasstate'] = more['CASES']['aliasstate']
cp['aliasstate'] = more['EXPECTED']['aliasstate']
aliases = dict(normal='class Box:', generic="from typing import Generic, TypeVar\nT = TypeVar('T')\nclass Box(Generic[T]):",
               io="from typing import TextIO\nclass Box(TextIO):")
for name, head in aliases.items():
    cases[name] = head + '''
    same = object.__eq__

x,y = Box(),Box()
a,b = x.same,x.same
print('identity', Box.same is object.__eq__, a is object.__eq__, a is b, a == b, hash(a)==hash(b))
try:
    print('bound',a(x) is True,a(y) is NotImplemented)
except TypeError:
    print('unbound',a(x,x) is True,a(x,y) is NotImplemented)
'''
    cp[name] = 'identity True False False True True\nbound True True\n'
unbound = 'identity True True True True True\nunbound True True\n'
partial = 'identity True False False False False\nbound True True\n'
hash_old = 'old-hash-wrapper False False True False False 3\nold-hash-class False\n'
assert len(cases) == 9
rows,tools,bad = {},{},[]
for key,src in cases.items():
    path = out/(key+'.py.txt')
    path.write_text(src)
    for env,version in [('cp9','3.9.25'),('cp12','3.12.13')]:
        exe = w/env/'bin/python'
        assert subprocess.check_output([exe,'-IBS','-c','import platform;print(platform.python_version())']).strip()==version.encode()
        p = run(out/(env+'-'+key), [exe,'-IBS',path])
        assert (p.returncode,p.stdout,p.stderr)==(0,cp[key].encode(),b''),key

for tag in ['stock','prior','candidate']:
    cli = w/('target-'+tag)/'debug/ryupy'
    lib, = cli.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    tools[tag] = dict(cli=sha(cli),runtime=sha(lib))
    (out/'tools.json').write_text(json.dumps(tools,indent=2))
    for key,code in cases.items():
        if tag=='stock' and key not in [*aliases,'hashprior']:
            continue
        d = out/(tag+'-'+key)
        d.mkdir()
        expected = cp[key]
        if key=='hashprior':
            expected = hash_old
        elif key in aliases:
            if tag=='stock' or (tag=='candidate' and key!='normal'):
                expected = unbound
            elif tag=='prior' and key!='normal':
                expected = partial
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)/'entry.py'
            product = Path(td)/'out'
            src.write_text(code)
            assert sha(src)==sha(out/(key+'.py.txt'))
            p = run(d/'build',[cli,'--native','build',src,'--diagnostic-stages','-o',product])
            if p.returncode:
                bad.append([tag,key,'build'])
                continue
            assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                           x.name.lower() in ('ryupy.cpython.dll','cpython-provider.json') or
                           x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in product.rglob('*'))
            plan, = product.rglob('entry.source-plan.json')
            shutil.copyfile(plan,d/'plan.json')
            mods = json.loads(plan.read_bytes())['modules']
            assert mods['__main__']['provider']=='user_source'
            assert Path(mods['__main__']['source']).resolve(strict=True)==src
            if key in ('generic','io'):
                assert mods['typing']['provider']=='csharp_runtime'
                assert all(m['provider']=='csharp_runtime' for k,m in mods.items() if k!='__main__')
            else:
                assert set(mods)=={'__main__'}
            move = tempfile.TemporaryDirectory()
            app = Path(move.name)/'原样 搬迁'
            shutil.copytree(product,app)
        try:
            assert not Path(td).exists()
            dll = app/'internal/entry.dll'
            assert sha(dll.with_name('RyuPy.Runtime.dll'))==sha(lib)
            env = dict(PATH='/missing', DOTNET_ROOT=str(dotnet.parent), HOME=str(d),
                       PYTHONPATH='/missing',PYTHONHOME='/missing',LC_ALL='C.UTF-8')
            trace = d/'trace.txt'
            for mode,cmd in [('plain',[dotnet,dll]),('traced',[shutil.which('strace'),'-f','-s','4096','-e',
                             'trace=%file,execve,execveat','-o',trace,'--',dotnet,dll])]:
                p = run(d/mode,cmd,env)
                ident = tag+'/'+key+'/'+mode
                rows[ident]=dict(source=hashlib.sha256(code.encode()).hexdigest(),pe=sha(dll),runtime=sha(lib),
                                 cp_exact=(p.returncode,p.stdout,p.stderr)==(0,cp[key].encode(),b''),
                                 expected=expected,actual=p.stdout.decode(),status=p.returncode)
                if (p.returncode,p.stdout,p.stderr)!=(0,expected.encode(),b''):
                    bad.append([ident,p.stdout.decode(),p.stderr.decode()])
            if not clean(trace.read_bytes()):
                bad.append([tag,key,'trace'])
        finally:
            move.cleanup()
        (out/'rows.json').write_text(json.dumps(rows,indent=2,sort_keys=True))
print('observations',len(rows),'failures',bad,'promotion=false',flush=True)
assert len({t['runtime'] for t in tools.values()})==3 and len(rows)==44 and not bad
