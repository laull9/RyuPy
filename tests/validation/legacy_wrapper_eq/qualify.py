"""Corrected root vs corrected root + ordinary method-wrapper value protocol, never enabling the dataclass or async overlays."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, value):
    p.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def adapted(aot):
    # Keep the original ILC, manifest, strace and OneFile fd guards. This fixture
    # imports nothing; don't add contextlib just to satisfy a fixture-specific check.
    text = aot.read_text()
    old = "modules['contextlib']['provider'] == 'csharp_runtime'"
    new = ("set(modules) == {'__main__'} and "
           "Path(modules['__main__']['source']).resolve(strict=True) == (root.parent.parent / 'minimal.py').resolve(strict=True)")
    assert text.count(old) == 1
    # ilc(root) sees <tmp>/out/minimal.build; publish writes <tmp>/minimal.py.
    # Save the plan before validating it so a rejected receipt remains diagnosable.
    read = "    modules = json.loads(plan.read_bytes())['modules']"
    copy = "for file in (plan, project, rsp):"
    assert text.count(read) == text.count(copy) == 1
    text = text.replace(read, "    shutil.copyfile(plan, d / plan.name)\n" + read)
    return text.replace(copy, "for file in (project, rsp):").replace(old, new)


def fixtures(legacy, extra, more):
    cases = {**legacy['ROOT_CASES'], **extra['EXTRA_CASES']}
    outputs = {**legacy['ROOT_EXPECTED'], **extra['EXTRA_EXPECTED']}
    assert cases.keys() == outputs.keys() and len(cases) == 9
    assert not cases.keys() & more['CASES'].keys()
    cases.update(more['CASES'])
    outputs.update(more['EXPECTED'])
    assert cases.keys() == outputs.keys() and len(cases) == 14
    cases['minimal'] = cases['wrapper'] + '\n\n' + cases['aliasstate']
    outputs['minimal'] = outputs['wrapper'] + outputs['aliasstate']
    return cases, outputs


def main():
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _, lab, receipt, old, corrected, cp9, cp12, mode = sys.argv
    lab, receipt, old, corrected = map(Path, (lab, receipt, old, corrected))
    legacy = runpy.run_path(str(lab / 'verify.py'))
    extra = runpy.run_path(str(lab / 'cases.py'))
    run, clean = legacy['run'], legacy['clean']
    cases, outputs = fixtures(legacy, extra, runpy.run_path(str(lab / 'additional.py')))
    diagnostic = {'supcls', 'hashprior', 'generic', 'io', 'ordinary', 'bare'}
    guards = {}
    pre = {
        'wrapper': ('Plain False False True False False 3 None\nTrue True True True\n'
                    'Alias False False True False False 3 None\nTrue True True True\n'
                    'trap False False False True True\ncache True True False True True\n'),
        'aliasstate': ('index 3 1 2 False False\nset 3 False False\ntuple False False None\n'
                       'held True 1 True True\nagain False False False None True\n'),
    }
    pre['minimal'] = pre['wrapper'] + pre['aliasstate']
    expected_prior = {
        'hashprior': (0, b'old-hash-wrapper False False True False False 3\nold-hash-class False\n', b''),
        'supcls': (1, b'', b'NotImplementedError: explicit super class receivers and native layouts are not supported\n'),
    }
    assert outputs['supzero'] == 'zero True True True\n'
    if mode == 'reference':
        for cp, version in [(cp9, '3.9.25'), (cp12, '3.12.13')]:
            assert subprocess.check_output([cp, '-IBS', '-c', 'import platform; print(platform.python_version())']).strip() == version.encode()
            for key, code in cases.items():
                with tempfile.TemporaryDirectory() as tmp:
                    src = Path(tmp) / 'entry.py'
                    src.write_text(code)
                    d = receipt / (version + '-' + key)
                    p = run(d, [cp, '-IBS', src])
                    (d / 'source.sha256').write_text(sha(src))
                    assert (p.returncode, p.stdout, p.stderr) == (0, outputs[key].encode(), b''), key
        return
    if mode in ('standalone', 'onefile'):
        assert json.loads((receipt / 'scope.json').read_bytes())['jit_required_pass']
        with tempfile.TemporaryDirectory() as tmp:
            helper = Path(tmp) / 'exact.py'
            helper.write_text(adapted(lab / 'run.py'))
            (receipt / (mode + '-helper.sha256')).write_text(sha(helper))
            gate = runpy.run_path(str(helper))
            frozen = hashlib.sha256(outputs['minimal'].encode()).hexdigest()
            for version in ('3.9.25','3.12.13'):
                assert sha(receipt / (version + '-minimal') / 'stdout') == frozen
            fixture = {'cases': cases, 'expected': {'minimal': frozen}}
            gate['publish'](corrected, receipt, fixture, mode == 'onefile')
            assert json.loads((receipt / mode / 'verified.json').read_bytes())['source'] == hashlib.sha256(cases['minimal'].encode()).hexdigest()
        return
    assert mode == 'jit'
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    tools = {}
    rows = {}
    bad = []
    for tag, target in [('old', old), ('corrected', corrected)]:
        cli = target / 'debug/ryupy'
        lib, = cli.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        tools[tag] = dict(cli=sha(cli), runtime=sha(lib))
        save(receipt / 'tools.json', tools)
        for key, code in cases.items():
            d = receipt / (tag + '-' + key)
            d.mkdir()
            row = rows[tag + '/' + key] = {'diagnostic_only': key in diagnostic}
            with tempfile.TemporaryDirectory() as td:
                src = Path(td) / ('minimal.py' if key == 'minimal' else 'entry.py')
                out = Path(td) / 'out'
                src.write_text(code)
                source = row['source'] = sha(src)
                for version in ('3.9.25','3.12.13'):
                    assert source == (receipt / (version + '-' + key) / 'source.sha256').read_text()
                p = run(d / 'build', [cli, '--native', 'build', src, '--diagnostic-stages', '-o', out])
                row['build'] = p.returncode
                if p.returncode:
                    # Diagnostics are observations only, never passes for a blocked program.
                    if key not in ('generic', 'io') or p.returncode != 1 or b'[E0100]' not in p.stderr:
                        bad.append((tag, key, 'build'))
                    message = b'\n'.join(line for line in p.stderr.splitlines()
                                           if not line.startswith(b'[ryupy-stage]')).replace(os.fsencode(td), b'<tmp>')
                    guards[tag, key] = ('compile refusal', p.returncode, message)
                    save(receipt / 'rows.json', rows)
                    continue
                assert sha(src) == source
                assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                               x.name.lower() in ('ryupy.cpython.dll', 'cpython-provider.json') or
                               x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in out.rglob('*'))
                plan, = out.rglob(src.stem + '.source-plan.json')
                shutil.copyfile(plan, d / 'plan.json')
                mods = json.loads(plan.read_bytes())['modules']
                assert mods['__main__']['provider'] == 'user_source'
                if key in ('generic', 'io'):
                    assert mods['typing']['provider'] == 'csharp_runtime'
                    assert all(m['provider'] == 'csharp_runtime' for k, m in mods.items() if k != '__main__')
                else:
                    assert set(mods) == {'__main__'}
                assert Path(mods['__main__']['source']).resolve(strict=True) == src
                move = tempfile.TemporaryDirectory()
                app = Path(move.name) / '原样 搬迁'
                shutil.copytree(out, app)
            try:
                assert not Path(td).exists()
                dll = app / 'internal' / (src.stem + '.dll')
                runtime = dll.with_name('RyuPy.Runtime.dll')
                assert sha(runtime) == tools[tag]['runtime']
                row.update(pe=sha(dll), runtime=sha(runtime))
                if key == 'minimal' and tag == 'corrected':
                    (receipt / 'trial').mkdir()
                    shutil.copyfile(runtime, receipt / 'trial/RyuPy.Runtime.dll')
                env = dict(PATH='/missing', DOTNET_ROOT=str(dotnet.parent), HOME=str(d),
                           PYTHONPATH='/missing', PYTHONHOME='/missing', LC_ALL='C.UTF-8')
                trace = d / 'trace.txt'
                wanted = outputs[key]
                if tag == 'old' and key in pre:
                    wanted = pre[key]
                    assert wanted != outputs[key]
                observations = []
                for arm, cmd in [('plain', [dotnet, dll]),
                                 ('traced', [shutil.which('strace'), '-f', '-s', '4096', '-e', 'trace=%file,execve,execveat',
                                             '-o', trace, '--', dotnet, dll])]:
                    p = run(d / arm, cmd, env)
                    observations.append((p.returncode, p.stdout, p.stderr))
                    row[arm] = {'exit': p.returncode, 'cp_exact': observations[-1] == (0, outputs[key].encode(), b'')}
                    if key not in diagnostic and observations[-1] != (0, wanted.encode(), b''):
                        bad.append((tag, key, arm))
                    if p.returncode not in (0, 1):
                        bad.append((tag, key, arm, 'abnormal exit'))
                if key in diagnostic:
                    guards[tag, key] = ('runtime', *observations[0])
                    if key in expected_prior and observations[0] != expected_prior[key]:
                        bad.append((tag, key, 'historical control drift'))
                if not clean(trace.read_bytes()) or observations[0] != observations[1]:
                    bad.append((tag, key, 'trace drift'))
                save(receipt / 'rows.json', rows)
            finally:
                move.cleanup()
    assert tools['old']['runtime'] != tools['corrected']['runtime']
    for key in diagnostic:
        if guards['old', key] != guards['corrected', key]:
            bad.append((key, 'guard changed'))
    scope = dict(jit_required_pass=not bad, failures=bad, diagnostic_only=sorted(diagnostic),
                 frozen20='not run', promotion=False, aot_scope='wrapper + aliasstate only', foreign_runtime='not run')
    save(receipt / 'scope.json', scope)
    print(json.dumps(scope))
    assert not bad


if __name__ == '__main__':
    main()
