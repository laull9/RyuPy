"""JIT only. Ordinary + Generic[T] pair, not ABCMeta support or source-package execution."""
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
PROBE = HERE.parent / 'anyio_native_frontier'
N = runpy.run_path(str(PROBE / 'probe.py'))
run, save, sha = [N[k] for k in ('run','save','sha')]
clean = runpy.run_path(str(HERE.parent / 'dataclass_no_eq/verify.py'))['clean']
POS = ('ordinary','pair','late')
HELD = {'changed': b'True\nheld generic pair: modified Generic root\nTrue\n'}
REJECT = ('root',)
CPONLY = ('full','conflict','refresh')


def reference():
    assert len(cp) == 3
    for name in POS + tuple(HELD) + REJECT + CPONLY:
        outputs = []
        for py, version in zip(cp, ('3.9.25','3.12.13','3.13.3'), strict=True):
            driver = ('import runpy,sys;assert sys.version.split()[0]==sys.argv[1];'
                      'runpy.run_path(sys.argv[2],run_name="__main__")')
            p = run(out, name+'-'+version, [py,'-IBS','-c',driver,version,HERE/(name+'.py')])
            assert (p.returncode,p.stderr)==(0,b'') and p.stdout
            outputs.append(p.stdout)
        x,y,z=outputs
        if name=='root':
            assert x.replace(b"with abstract method finish",b"without an implementation for abstract method 'finish'")==y==z and x!=y
        elif name=='conflict':
            assert x==y and x.replace(b'resolution\norder',b'resolution order')==z and x!=z
        else:
            assert x==y==z
        if name in HELD:
            assert x!=HELD[name]


def check_moved(dst, app, digest, expected, case):
    runtime = app / 'internal/RyuPy.Runtime.dll'
    dll = app / 'internal/main.dll'
    assert sha(runtime.read_bytes()) == digest and dll.read_bytes()[:2] == b'MZ'
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    env = dict(PATH='/missing', HOME=str(dst), DOTNET_ROOT=str(dotnet.parent),
               PYTHONPATH='/missing', PYTHONHOME='/missing', LC_ALL='C.UTF-8')
    trace = dst / 'trace.txt'
    result = dict(pe=sha(dll.read_bytes()), runtime=digest)
    for step, argv in [('plain', [dotnet, dll]), ('traced', [shutil.which('strace'), '-f', '-s', '4096',
                        '-e', 'trace=%file,execve,execveat', '-o', trace, '--', dotnet, dll])]:
        p = run(dst, step, argv, cwd=dst, env=env)
        if expected is None:
            result[step] = (p.returncode == 1 and not p.stdout and
                b'NotImplementedError: ordinary multiple inheritance requires real ordinary classes or object' in p.stderr)
        else:
            result[step] = (p.returncode, p.stdout, p.stderr) == (0, expected, b'')
    result['no_python'] = clean(trace.read_bytes())
    save(dst / 'result.json', result)
    assert result['plain'] and result['traced'] and result['no_python'], result


def check(case, dst):
    with tempfile.TemporaryDirectory(dir=work) as folder:
        root = Path(folder)
        deps = root / 'packages'
        deps.mkdir()
        src = root / 'main.py'
        src.write_bytes((HERE/(case+'.py')).read_bytes())
        src.chmod(0o444)
        files = N['snapshot'](deps)
        entry = sha(src.read_bytes())
        save(dst / 'scope.json', dict(entry=entry, flags=[], files=files))
        build = root / 'build'
        p = N['compile_case'](tool, src, deps, build, dst, [])
        assert files == N['snapshot'](deps) and entry == sha(src.read_bytes())
        if case in REJECT:
            assert p.returncode == 1 and b'[E0100]' in p.stderr
            assert b'metaclass' in p.stderr or '元类'.encode() in p.stderr
            assert not list(build.rglob('main.dll'))
            return 'BUILD_HELD'
        if p.returncode:
            raise RuntimeError(('build failed', N['classification'](p.returncode,p.stderr)))
        plan, = build.rglob('main.source-plan.json')
        shutil.copyfile(plan, dst / 'plan.json')
        mods = json.loads(plan.read_bytes())['modules']
        assert mods['__main__']['provider'] == 'user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True) == src
        want = {'__main__'}
        if case!='ordinary':
            want.add('typing')
            assert mods['typing']['provider'] == 'csharp_runtime'
        assert set(mods) == want, list(mods)
        assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                       x.name in ('RyuPy.CPython.dll','cpython-provider.json') or
                       x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in build.rglob('*'))
        app = dst / 'moved 异地'
        shutil.copytree(build, app)
    assert not src.exists() and not deps.exists()
    oracle = (out / (case + '-3.12.13.stdout')).read_bytes()
    if stage=='stock' and case=='pair':
        check_moved(dst,app,digest,None,case)
        return 'RUNTIME_HELD'
    held = HELD.get(case)
    if held is not None:
        assert held != oracle
    check_moved(dst, app, digest, held or oracle, case)
    return 'RUNTIME_HELD' if held is not None else 'MOVED_MATCH'


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _, stage, target, workspace, *cp = sys.argv
    out, work = Path(target), Path(workspace)
    if stage == 'reference':
        reference()
        sys.exit()
    assert stage in ('stock', 'trial')
    EXPECTED = {'pair':'RUNTIME_HELD','ordinary':'MOVED_MATCH','root':'BUILD_HELD'} if stage == 'stock' else {
        **dict.fromkeys(POS,'MOVED_MATCH'), **dict.fromkeys(HELD,'RUNTIME_HELD'),
        **dict.fromkeys(REJECT,'BUILD_HELD')}
    tool = work / ('target-' + stage) / 'debug/ryupy'
    runtime, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    digest = sha(runtime.read_bytes())
    save(out / (stage+'-pair-tools.json'), dict(runtime=digest, compiler=sha(tool.read_bytes())))
    if stage=='trial':
        old=json.loads((out/'stock-pair-tools.json').read_bytes())
        assert old['runtime']!=digest and old['compiler']!=sha(tool.read_bytes())
    actual = {}
    for case in EXPECTED:
        dst = out / (stage+'-pair-' + case)
        dst.mkdir()
        try:
            actual[case] = check(case, dst)
        except Exception:
            actual[case] = 'FAIL'
            (dst / 'failure.txt').write_text(traceback.format_exc())
        save(out / (stage+'-pair-results.json'), actual)
    print(actual)
    if 'FAIL' in actual.values() or actual != EXPECTED:
        raise RuntimeError(('not qualified', actual))
