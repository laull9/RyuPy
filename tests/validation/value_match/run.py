"""JIT-only: record expression parity, value-pattern lowering and genuine AnyIO are separate."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / 'cases.json').read_text())
CASES, RED = DATA['cases'], DATA['negative']
REF = HERE.parent / 'anyio_native_frontier/probe.py'
native = runpy.run_path(str(REF))
clean = runpy.run_path(str(HERE.parent / 'dataclass_no_eq/verify.py'))['clean']
save, run, sha = native['save'], native['run'], native['sha']
EG_URL = 'https://files.pythonhosted.org/packages/36/f4/c6e662dade71f56cd2f3735141b265c3c79293c109549c1e6933b0651ffc/exceptiongroup-1.3.0-py3-none-any.whl'
EG_SHA = '4d111e6e0c13d0644cad6ddaa7ed0261a0b36971f6d23e7ec9b4b9097da78a10'
FUTURE = '610ab9ba19c29ca40c403eb6b4e2dfcc49bb7545d8dc6428ac9747ea085f8084'


def packages(wheels, folder, out):
    files = native['unpack'](wheels, folder)
    assert files == json.loads((out / 'members.json').read_bytes())
    assert files['anyio/_core/_futures.py'] == FUTURE
    return files


def reference(out, wheels, cp):
    extra = wheels.parent / Path(EG_URL).name
    run(out, 'get-exceptiongroup', ['curl', '--proto', '=https', '-fsS', '--retry', '3',
        '--max-time', '60', '-o', extra, EG_URL], timeout=270).check_returncode()
    assert sha(extra.read_bytes()) == EG_SHA
    extra.chmod(0o444)
    save(out / 'extra.json', dict(url=EG_URL, sha256=EG_SHA, only='3.10.22'))
    with tempfile.TemporaryDirectory(dir=wheels.parent) as w:
        deps = Path(w) / 'packages'
        files = packages(wheels, deps, out)
        for idx, (py, version) in enumerate(zip(cp, ['3.9.25','3.10.22','3.12.13','3.13.3'], strict=True)):
            assert subprocess.check_output([py, '-IBS', '-c', 'import platform;print(platform.python_version())']).strip() == version.encode()
            folder = out / ('oracle-' + version)
            folder.mkdir()
            for name, (code, output) in CASES.items():
                src = Path(w) / 'subject.py'
                src.write_text(code)
                target = deps / 'anyio/_core/_futures.py' if name == 'future' else src
                if not idx and name not in ('key', 'rich'):
                    # 3.9 doesn't have this syntax. slots= support also starts at 3.10.
                    if name == 'slotted':
                        continue
                    p = run(folder, name, [py, '-IBS', '-c',
                        'import sys;compile(open(sys.argv[1],"rb").read(),sys.argv[1],"exec")', target])
                    assert p.returncode == 1 and b'SyntaxError' in p.stderr and b'match ' in p.stderr
                    continue
                imports = [str(deps), str(extra)] if idx == 1 else [str(deps)]
                driver = 'import runpy,sys;sys.path[:0]=sys.argv[2:];runpy.run_path(sys.argv[1],run_name="__main__")'
                p = run(folder, name, [py, '-IBS', '-c', driver, src, *imports])
                assert (p.returncode, p.stdout, p.stderr) == (0, output.encode(), b''), (name, version)
            if idx:
                for name, source in RED.items():
                    run(folder, name, [py, '-IBS', '-c', source]).check_returncode()
        assert files == native['snapshot'](deps)


def check_moved(dst, app, digest, expected):
    runtime = app / 'internal/RyuPy.Runtime.dll'
    dll = app / 'internal/subject.dll'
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


def one(name, arm, tool, digest, out, wheels, dst):
    code, expected = CASES.get(name, (RED.get(name), ''))
    with tempfile.TemporaryDirectory(dir=wheels.parent) as w:
        tmp = Path(w)
        deps, src, build = tmp / 'packages', tmp / 'subject.py', tmp / 'build'
        files = packages(wheels, deps, out) if name == 'future' else {}
        if not files:
            deps.mkdir()
        src.write_text(code)
        src.chmod(0o444)
        p = native['compile_case'](tool, src, deps, build, dst, [])
        assert src.read_text() == code and files == native['snapshot'](deps)
        if name in RED or (name == 'ordinary' and arm != 'trial'):
            symbol = b'match '
            assert p.returncode == 1 and b'[E0100]' in p.stderr and symbol in p.stderr and b'subject.py:' in p.stderr
            if name in RED and name != 'class_body':
                assert b'unsupported match:' in p.stderr
            return 'UNSUPPORTED_EXPECTED'
        if name == 'future' and arm != 'trial':
            assert p.returncode == 1 and b'[E0100]' in p.stderr and b'_futures.py:68:9' in p.stderr
            return 'BASELINE_BLOCKER'
        assert p.returncode == 0, 'see raw build.stderr'
        plan, = build.rglob('subject.source-plan.json')
        shutil.copyfile(plan, dst / 'plan.json')
        mods = json.loads(plan.read_bytes())['modules']
        assert mods['__main__']['provider'] == 'user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True) == src
        if files:
            assert 'anyio._core._futures' in mods and 'anyio' in mods
        for module, row in mods.items():
            if module == '__main__' or row['provider'] == 'csharp_runtime':
                continue
            assert row['provider'] == 'user_source'
            path = Path(row['source']).resolve(strict=True)
            key = path.relative_to(deps).as_posix()
            stem = module.replace('.', '/')
            assert key in (stem + '.py', stem + '/__init__.py') and sha(path.read_bytes()) == files[key]
        assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                       x.name in ('RyuPy.CPython.dll','cpython-provider.json') or
                       x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in build.rglob('*'))
        app = dst / '原样 搬迁'
        shutil.copytree(build, app)
    assert not tmp.exists()
    if name == 'key' and arm == 'baseline':
        # Original identity shortcut, intentionally NOT a CP pass.
        wrong = expected.replace('True True False 1 True 0 True 0', 'True True True 0 True 0 True 0')
        assert wrong != expected
        check_moved(dst, app, digest, wrong.encode())
        return 'BASELINE_WRONG_REPRODUCED'
    check_moved(dst, app, digest, expected.encode())
    return 'MOVED_MATCH'


def require_results(actual, expected):
    if 'FAIL' in actual.values() or not expected or actual != expected:
        raise RuntimeError(('incomplete or failed validation', actual, expected))


def result_selftest():
    expected = {'original-narrow': 'MOVED_MATCH', 'capture': 'UNSUPPORTED_EXPECTED'}
    require_results(dict(expected), expected)
    for invalid in ({'original-narrow': 'FAIL'}, dict(expected, capture='FAIL'),
                    dict(expected, capture='MOVED_MATCH'), {},
                    {**expected, 'original-narrow': 'UNSUPPORTED_EXPECTED'}):
        try:
            require_results(invalid, expected)
        except RuntimeError:
            continue
        raise RuntimeError(('accepted invalid receipt', invalid))


def check(arm, out, work):
    tools = work / ('target-' + arm)
    tool = tools / 'debug/ryupy'
    runtime, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    digest = sha(runtime.read_bytes())
    assert digest == sha((out / arm / '原样 搬迁/internal/RyuPy.Runtime.dll').read_bytes())
    folder = out / ('gate-' + arm)
    folder.mkdir()
    save(folder / 'tools.json', dict(runtime=digest, compiler=sha(tool.read_bytes())))
    rec = {}
    cases = ['key', 'slotted', 'ordinary', 'future']
    if arm != 'baseline':
        cases.append('rich')
    if arm == 'trial':
        cases += ['effects','lexical','same', *RED]
    for name in cases:
        dst = folder / name
        dst.mkdir()
        try:
            rec[name] = one(name, arm, tool, digest, out, work / 'wheels', dst)
        except Exception as exc:
            rec[name] = 'FAIL'
            (dst / 'failure.txt').write_text(traceback.format_exc())
            print(arm, name, type(exc).__name__, str(exc)[:240], flush=True)
        save(folder / 'results.json', rec)
    if arm == 'trial':
        sys.path.insert(0, str(Path.cwd() / 'tests'))
        try:
            native['qualify']('jit', tools, out, work / 'wheels', {})
            rec['original-narrow'] = 'MOVED_MATCH'
        except Exception:
            rec['original-narrow'] = 'FAIL'
            (folder / 'narrow.txt').write_text(traceback.format_exc())
        save(folder / 'results.json', rec)
        runs = [json.loads((out / ('gate-' + k) / 'tools.json').read_bytes())
                for k in ('baseline','expr','trial')]
        assert runs[0]['runtime'] != runs[1]['runtime'] == runs[2]['runtime'], runs
        assert len({r['compiler'] for r in runs}) == 3
    print(arm, rec, flush=True)
    expected = {'key': 'MOVED_MATCH', 'slotted': 'MOVED_MATCH',
                'ordinary': 'UNSUPPORTED_EXPECTED', 'future': 'BASELINE_BLOCKER'}
    if arm == 'baseline':
        expected['key'] = 'BASELINE_WRONG_REPRODUCED'
    else:
        expected['rich'] = 'MOVED_MATCH'
    if arm == 'trial':
        expected.update({name: 'UNSUPPORTED_EXPECTED' for name in RED})
        expected.update({name: 'MOVED_MATCH' for name in
                         ('ordinary', 'future', 'effects', 'lexical', 'same', 'original-narrow')})
    require_results(rec, expected)


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    result_selftest()
    _, arm, d, base, *cpythons = sys.argv
    if arm == 'reference':
        reference(Path(d), Path(base) / 'wheels', cpythons)
    else:
        assert arm in ('baseline','expr','trial')
        check(arm, Path(d), Path(base))
