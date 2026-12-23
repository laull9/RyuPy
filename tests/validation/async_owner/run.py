"""One pinned CLI. Instance owner is diagnostic only, never a package allowlist."""
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / 'aot/coroutine_super'
PROBE = HERE.parent / 'anyio_native_frontier'
N = runpy.run_path(str(PROBE / 'probe.py'))
run, save, sha = [N[k] for k in ('run','save','sha')]
clean = runpy.run_path(str(HERE.parent / 'dataclass_no_eq/verify.py'))['clean']
PACKAGE = 'anyio._core._tempfile'
OWNER = 'anyio/_core/_tempfile.py'
ORIGIN = '58462dc060a8900255006fa2972731830ea75d51c9a431edf6f4143c3cd1a9ee'
LEGACY = '5ed1ba21afe01e0fd50af91b4dda3d590333796a82c320cf529b2fb7eb621fa5'
SPANS = [314, 348, 355, 362, 369, 376, 383, 390, 397, 404, 429, 457]
EXPECTED = {
    'old-default': 'LEGACY_REFUSED', 'old-sibling': 'LEGACY_REFUSED',
    'old-owner': 'MOVED_MATCH', 'generic': 'MOVED_MATCH',
    'narrow-default': 'LEGACY_REFUSED', 'narrow-owner': 'MOVED_MATCH',
    'original': 'MOVED_MATCH'
}


def fixture(case, root):
    deps = root / 'packages'
    src = root / 'main.py'
    if case.startswith('old') or case == 'generic':
        deps.mkdir()
        subject = HERE / 'generic.py' if case == 'generic' else OLD / 'subject.py'
        for name, p in [('pause.py', OLD / 'pause.py'), ('subject.py', subject)]:
            (deps / name).write_bytes(p.read_bytes())
            (deps / name).chmod(0o444)
        src.write_bytes((OLD / 'main.py').read_bytes())
    else:
        files = N['unpack'](work / 'wheels', deps)
        assert files == json.loads((out / 'members.json').read_bytes()) and files[OWNER] == ORIGIN
        src.write_bytes(((HERE / 'original.py') if case == 'original' else (PROBE / 'narrow.py')).read_bytes())
    src.chmod(0o444)
    return src, deps, N['snapshot'](deps)


def reference():
    for case in ('old','generic','original'):
        with tempfile.TemporaryDirectory(dir=work) as folder:
            src, deps, files = fixture(case, Path(folder))
            driver = ('import runpy,sys;sys.path.insert(0,sys.argv[2]);'
                      'runpy.run_path(sys.argv[1],run_name="__main__")')
            streams = []
            for py, tag in zip(cp, ('312','313'), strict=True):
                p = run(out, case + '-' + tag, [py,'-IBS','-c',driver,src,deps])
                assert p.returncode == 0 and p.stdout and not p.stderr
                streams.append(p.stdout)
            assert streams[0] == streams[1] and files == N['snapshot'](deps)
            if case == 'old':
                assert sha(streams[0]) == LEGACY
            if case == 'original':
                assert streams[0] == b"False b'ab' b'cd' False\nTrue\nTrue b'ab' b'cd' False\nTrue\n"


def check_moved(dst, app, digest, expected):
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
        result[step] = (p.returncode, p.stdout, p.stderr) == (0, expected, b'')
    result['no_python'] = clean(trace.read_bytes())
    save(dst / 'result.json', result)
    assert result['plain'] and result['traced'] and result['no_python'], result


def check(case, dst):
    old = case.startswith('old') or case == 'generic'
    owner = 'subject' if old else PACKAGE
    if case == 'old-sibling':
        owner = 'pause'
    flags = [] if case.endswith('-default') else ['--instance-module', owner]
    with tempfile.TemporaryDirectory(dir=work) as folder:
        src, deps, files = fixture(case, Path(folder))
        entry = sha(src.read_bytes())
        save(dst / 'scope.json', dict(entry=entry, flags=flags, files=files))
        build = Path(folder) / 'build'
        p = N['compile_case'](tool, src, deps, build, dst, flags)
        assert files == N['snapshot'](deps) and entry == sha(src.read_bytes())
        if EXPECTED[case] == 'LEGACY_REFUSED':
            assert p.returncode == 1 and b'[E0100]' in p.stderr and '生成器内零参 super'.encode() in p.stderr
            if old:
                assert b'subject.py:18:39' in p.stderr
            else:
                assert all(f'_tempfile.py:{line}:'.encode() in p.stderr for line in SPANS)
                assert b'_tempfile.py:314:20' in p.stderr
            return 'LEGACY_REFUSED'
        if p.returncode:
            raise RuntimeError(('build failed', N['classification'](p.returncode,p.stderr)))
        plan, = build.rglob('main.source-plan.json')
        shutil.copyfile(plan, dst / 'plan.json')
        mods = json.loads(plan.read_bytes())['modules']
        assert mods['__main__']['provider'] == 'user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True) == src
        required = {'subject','pause'} if old else {'anyio', 'anyio._core', PACKAGE}
        if case.startswith('narrow'):
            required.update(json.loads((out / 'reference-modules.json').read_bytes())['source'])
        else:
            if case == 'original':
                required.update(('anyio._core._fileio', 'anyio._backends._asyncio', 'anyio.to_thread'))
        missing = sorted(required - set(mods))
        save(dst / 'missing.json', missing)
        for module, row in mods.items():
            if module == '__main__':
                continue
            if row['provider'] == 'csharp_runtime':
                assert module not in required and not module.startswith('anyio.')
                continue
            assert row['provider'] == 'user_source'
            path = Path(row['source']).resolve(strict=True)
            key = path.relative_to(deps).as_posix()
            stem = module.replace('.', '/')
            assert key in (stem + '.py', stem + '/__init__.py') and sha(path.read_bytes()) == files[key]
        assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                       x.name in ('RyuPy.CPython.dll','cpython-provider.json') or
                       x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in build.rglob('*'))
        app = dst / 'moved 异地'
        shutil.copytree(build, app)
    assert not src.exists() and not deps.exists()
    if case.startswith('narrow'):
        expected = b'True 19 2 clean\nFalse 19 3 clean\n'
        assert sha(expected) == N['ORACLE']
    else:
        expected = (out / (case.split('-')[0] + '-312.stdout')).read_bytes()
    check_moved(dst, app, digest, expected)
    assert not missing, ('missing static owners', missing)
    return 'MOVED_MATCH'


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _, stage, target, workspace, *cp = sys.argv
    out, work = Path(target), Path(workspace)
    if stage == 'reference':
        reference()
        sys.exit()
    assert stage == 'jit'
    tool = work / 'target-trial/debug/ryupy'
    runtime, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    digest = sha(runtime.read_bytes())
    assert digest == sha((out / 'trial/原样 搬迁/internal/RyuPy.Runtime.dll').read_bytes())
    save(out / 'owner-tools.json', dict(runtime=digest, compiler=sha(tool.read_bytes())))
    actual = {}
    for case in EXPECTED:
        dst = out / ('owner-' + case)
        dst.mkdir()
        try:
            actual[case] = check(case, dst)
        except Exception:
            actual[case] = 'FAIL'
            (dst / 'failure.txt').write_text(traceback.format_exc())
        save(out / 'owner-results.json', actual)
    print(actual)
    if 'FAIL' in actual.values() or actual != EXPECTED:
        raise RuntimeError(('not qualified', actual))
