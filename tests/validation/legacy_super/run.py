"""Isolated opt-in LegacySingleton native coroutine proof; no InstanceGlobals."""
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
POSITIVES = ('direct', 'alias', 'shadow', 'failure', 'cleanup')
NEGATIVES = ('module', 'generator')


def reference():
    assert len(cp) == 2
    for name in POSITIVES + NEGATIVES:
        outputs = []
        for py, version in zip(cp, ('3.9.25','3.12.13'), strict=True):
            driver = ('import runpy,sys;assert sys.version.split()[0]==sys.argv[2];'
                      'sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[3],run_name="__main__")')
            p = run(out, name + '-' + version, [py, '-IBS', '-c', driver, HERE, version, HERE / (name+'.py')])
            assert (p.returncode, p.stderr) == (0, b'') and p.stdout
            outputs.append(p.stdout)
        assert outputs[0] == outputs[1], name


def check_moved(dst, app, digest, expected):
    runtime = app / 'internal/RyuPy.Runtime.dll'
    dll = app / 'internal/main.dll'
    assert sha(runtime.read_bytes()) == digest and dll.read_bytes()[:2] == b'MZ'
    assert b'CallZeroWithFrame\0' in dll.read_bytes()
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    env = dict(PATH='/missing', HOME=str(dst), DOTNET_ROOT=str(dotnet.parent),
               PYTHONPATH='/missing', PYTHONHOME='/missing', LC_ALL='C.UTF-8')
    trace = dst / 'trace.txt'
    result = dict(pe=sha(dll.read_bytes()), runtime=digest)
    for step, argv in [('plain', [dotnet, dll]), ('traced', [shutil.which('strace'), '-f', '-s', '4096',
                        '-e', 'trace=%file,execve,execveat', '-o', trace, '--', dotnet, dll])]:
        p = run(dst, step, argv, cwd=dst, env=env)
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
        pause = deps / 'pause.py'
        for p, origin in [(src, case+'.py'), (pause, 'pause.py')]:
            p.write_bytes((HERE / origin).read_bytes())
            p.chmod(0o444)
        files = N['snapshot'](deps)
        entry = sha(src.read_bytes())
        save(dst / 'scope.json', dict(entry=entry, flags=[], files=files))
        build = root / 'build'
        p = N['compile_case'](tool, src, deps, build, dst, [])
        assert files == N['snapshot'](deps) and entry == sha(src.read_bytes())
        if stage == 'stock' or case in NEGATIVES:
            reason = ('生成器内零参 super'.encode() if stage == 'stock' else
                      b'legacy super: requires ordinary coroutine frame and no module super binding')
            assert p.returncode == 1 and b'[E0100]' in p.stderr and reason in p.stderr
            assert not list(build.rglob('main.dll'))
            return 'REFUSED'
        if p.returncode:
            raise RuntimeError(('build failed', N['classification'](p.returncode,p.stderr)))
        plan, = build.rglob('main.source-plan.json')
        shutil.copyfile(plan, dst / 'plan.json')
        mods = json.loads(plan.read_bytes())['modules']
        assert mods['__main__']['provider'] == 'user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True) == src
        assert set(mods) == {'__main__', 'pause'}
        assert mods['pause']['provider'] == 'user_source'
        assert Path(mods['pause']['source']).resolve(strict=True) == pause
        assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                       x.name in ('RyuPy.CPython.dll','cpython-provider.json') or
                       x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in build.rglob('*'))
        app = dst / 'moved 异地'
        shutil.copytree(build, app)
    assert not src.exists() and not deps.exists()
    expected = (out / (case + '-3.12.13.stdout')).read_bytes()
    check_moved(dst, app, digest, expected)
    return 'MOVED_MATCH'


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _, stage, target, workspace, *cp = sys.argv
    out, work = Path(target), Path(workspace)
    if stage == 'reference':
        reference()
        sys.exit()
    assert stage in ('stock', 'trial')
    EXPECTED = {'direct': 'REFUSED'} if stage == 'stock' else {
        **dict.fromkeys(POSITIVES, 'MOVED_MATCH'), **dict.fromkeys(NEGATIVES, 'REFUSED')}
    tool = work / ('target-' + stage) / 'debug/ryupy'
    runtime, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    digest = sha(runtime.read_bytes())
    save(out / (stage+'-tools.json'), dict(runtime=digest, compiler=sha(tool.read_bytes())))
    actual = {}
    for case in EXPECTED:
        dst = out / (stage+'-' + case)
        dst.mkdir()
        try:
            actual[case] = check(case, dst)
        except Exception:
            actual[case] = 'FAIL'
            (dst / 'failure.txt').write_text(traceback.format_exc())
        save(out / (stage+'-results.json'), actual)
    print(actual)
    if 'FAIL' in actual.values() or actual != EXPECTED:
        raise RuntimeError(('not qualified', actual))
