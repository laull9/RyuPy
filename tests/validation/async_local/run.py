"""Private 0d4 experiment. One compiler feature differs; no provider or source rewrite."""
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
V = runpy.run_path(str(HERE.parent / 'value_match/run.py'))
native, run, save, sha = [V[k] for k in ('native','run','save','sha')]
data = json.loads((HERE / 'cases.json').read_bytes())
positive, negative = data['cases'], data['negative']
assert not set(positive) & set(V['CASES'])
V['CASES'].update(positive)
SOURCE = 'anyio/_core/_synchronization.py'
ORIGIN = '814b478ed64c7ff4c13f23767e5f3b3977e676b31f6b1f0ae31ab36b06c9fb4e'


def reference(cp):
    with tempfile.TemporaryDirectory(dir=work) as folder:
        root = Path(folder)
        deps = root / 'packages'
        files = V['packages'](wheels, deps, out)
        assert files[SOURCE] == ORIGIN
        method = b''.join((deps / SOURCE).read_bytes().splitlines(True)[362:377])
        assert positive['wait_for'][0].encode().count(method) == 1
        for py, version in zip(cp, ['3.12.13', '3.13.3'], strict=True):
            dest = out / ('binding-' + version)
            dest.mkdir()
            for name, (code, expected) in positive.items():
                p = run(dest, name, [py, '-IBS', '-c', code])
                assert (p.returncode, p.stdout, p.stderr) == (0, expected.encode(), b''), name
            for name, source in negative.items():
                run(dest, name, [py, '-IBS', '-c', source]).check_returncode()
            driver = 'import runpy,sys;sys.path[:0]=sys.argv[2:];runpy.run_path(sys.argv[1],run_name="__main__")'
            p = run(dest, 'original', [py, '-IBS', '-c', driver, HERE / 'original.py', deps])
            assert (p.returncode, p.stdout, p.stderr) == (0, data['original'].encode(), b'')
        assert files == native['snapshot'](deps)


def refuse(tool, dst, name, text):
    with tempfile.TemporaryDirectory(dir=work) as folder:
        root = Path(folder)
        deps, src = root / 'deps', root / 'subject.py'
        deps.mkdir()
        src.write_text(text)
        src.chmod(0o444)
        p = native['compile_case'](tool, src, deps, root / 'build', dst, [])
        assert src.read_text() == text
        marker = b'locals' if name == 'reflection' else ':='.encode()
        assert p.returncode == 1 and b'[E0100]' in p.stderr and marker in p.stderr and b'subject.py:' in p.stderr
        return 'UNSUPPORTED_EXPECTED'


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


def check(arm):
    tools = work / ('target-' + arm)
    tool = tools / 'debug/ryupy'
    runtime, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    digest = sha(runtime.read_bytes())
    assert digest == sha((out / arm / '原样 搬迁/internal/RyuPy.Runtime.dll').read_bytes())
    base = out / ('binding-' + arm)
    base.mkdir()
    save(base / 'tools.json', dict(runtime=digest, compiler=sha(tool.read_bytes())))
    results = {}
    names = list(positive)
    if arm == 'trial':
        names.extend(negative)
    names.append('future')
    for name in names:
        dst = base / name
        dst.mkdir()
        try:
            if name in negative or (name in positive and arm == 'baseline'):
                text = negative[name] if name in negative else positive[name][0]
                results[name] = refuse(tool, dst, name, text)
            elif name == 'future' and arm == 'baseline':
                with tempfile.TemporaryDirectory(dir=work) as folder:
                    root = Path(folder)
                    deps, src = root / 'deps', root / 'subject.py'
                    files = V['packages'](wheels, deps, out)
                    code = V['CASES'][name][0]
                    src.write_text(code)
                    src.chmod(0o444)
                    p = native['compile_case'](tool, src, deps, root / 'build', dst, [])
                    assert files == native['snapshot'](deps) and src.read_text() == code
                    assert p.returncode == 1 and b'[E0100]' in p.stderr and b'_synchronization.py:374:20' in p.stderr
                    results[name] = 'BASELINE_BLOCKER'
            else:
                results[name] = V['one'](name, arm, tool, digest, out, wheels, dst)
        except Exception:
            results[name] = 'FAIL'
            (dst / 'failure.txt').write_text(traceback.format_exc())
        save(base / 'results.json', results)
    if arm == 'trial':
        sys.path.insert(0, str(Path.cwd() / 'tests'))
        try:
            native['qualify']('jit', tools, out, wheels, {})
            results['original-narrow'] = 'MOVED_MATCH'
        except Exception:
            results['original-narrow'] = 'FAIL'
            (base / 'narrow.txt').write_text(traceback.format_exc())
        save(base / 'results.json', results)
        before = json.loads((out / 'binding-baseline/tools.json').read_bytes())
        assert before['runtime'] == digest and before['compiler'] != sha(tool.read_bytes())
    print(arm, results, flush=True)
    expected = {name: 'UNSUPPORTED_EXPECTED' for name in positive}
    expected['future'] = 'BASELINE_BLOCKER'
    if arm == 'trial':
        expected = {name: 'UNSUPPORTED_EXPECTED' for name in negative}
        expected.update({name: 'MOVED_MATCH' for name in [*positive, 'future', 'original-narrow']})
    require_results(results, expected)


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    result_selftest()
    _, arm, d, w, *cp = sys.argv
    out, work = Path(d), Path(w)
    wheels = work / 'wheels'
    if arm == 'reference':
        reference(cp)
    else:
        assert arm in ('baseline','trial')
        check(arm)
