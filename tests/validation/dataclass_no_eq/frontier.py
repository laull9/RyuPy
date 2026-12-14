"""JIT-only. Capture the next real native stop; other diagnostics never count as AnyIO."""
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback


def main():
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _, module, evidence, stock, trial, cp12, cp13 = sys.argv
    d, stock, trial = map(Path, [evidence, stock, trial])
    a = runpy.run_path(module)
    save, run, sha = a['save'], a['run'], a['sha']
    entry = a['ENTRY']
    assert sha(entry.read_bytes()) == a['SOURCE']
    wheels = trial.parent / 'wheels'
    failed = []
    runtime = d / 'trial/原样 搬迁/internal/RyuPy.Runtime.dll'
    tools = {}
    for arm, target in [('stock', stock), ('trial', trial)]:
        tool = target / 'debug/ryupy'
        rt, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        tools[arm] = dict(compiler=sha(tool.read_bytes()), runtime=sha(rt.read_bytes()))
    save(d / 'tools.json', tools)
    assert tools['stock']['runtime'] != tools['trial']['runtime'] == sha(runtime.read_bytes())
    assert tools['stock']['compiler'] != tools['trial']['compiler']
    with tempfile.TemporaryDirectory(dir=wheels.parent) as w:
        root = Path(w)
        deps = root / 'packages'
        files = a['unpack'](wheels, deps)
        assert files == json.loads((d / 'members.json').read_text())
        for cp, label in [(cp12, '12'), (cp13, '13')]:
            p = run(d, 'real-init-' + label, [cp, '-IBS', Path(__file__).with_name('hot.py'), deps, entry])
            if p.returncode != 0 or p.stderr:
                failed.append('hot reference ' + label)
        dst = d / 'stock-narrow'
        dst.mkdir()
        src = root / 'narrow.py'
        src.write_bytes(entry.read_bytes())
        src.chmod(0o444)
        p = a['compile_case'](stock / 'debug/ryupy', src, deps, root / 'stock', dst, [])
        if not (p.returncode == 1 and b'[E0100]' in p.stderr and b'@dataclass(eq=False)' in p.stderr
                and str(deps / 'anyio/_core/_fileio.py:264:2').encode() in p.stderr):
            failed.append('original blocker not reproduced')
        assert a['snapshot'](deps) == files and sha(src.read_bytes()) == a['SOURCE']

    # Reuse exact signed native entry and controls; aot helper isn't used for flags=[].
    sys.path.insert(0, str(Path.cwd() / 'tests'))
    try:
        a['qualify']('jit', trial, d, wheels, {})
    except Exception as exc:
        save(d / 'stopped.json', dict(mode='jit', reason=str(exc), exception=type(exc).__name__))
        traceback.print_exc()
        failed.append('real AnyIO did not qualify')
    # Capture actual runtime diagnostics after the earlier compile-only controls.
    with tempfile.TemporaryDirectory(dir=wheels.parent) as w:
        root = Path(w)
        deps = root / 'packages'
        assert a['unpack'](wheels, deps) == files
        arms = {
            'scheduler': ('import asyncio\nasync def main():\n    await asyncio.sleep(0)\nasyncio.run(main())\n', b''),
            'inspect_api': ('from inspect import getsource, iscoroutine, getcoroutinestate\nprint("bound")\n', b'bound\n'),
        }
        for name, (code, expected) in arms.items():
            dst = d / ('runtime-' + name)
            dst.mkdir()
            source = root / (name + '.py')
            source.write_text(code)
            source.chmod(0o444)
            out = root / name
            p = a['compile_case'](trial / 'debug/ryupy', source, deps, out, dst, [])
            if p.returncode:
                continue
            plan, = out.rglob(name + '.source-plan.json')
            shutil.copyfile(plan, dst / 'plan.json')
            modules = json.loads(plan.read_bytes())['modules']
            assert modules['__main__']['provider'] == 'user_source'
            assert Path(modules['__main__']['source']).resolve() == source
            # Diagnostic only: a declared absence is not a delegated provider.
            # Keep strict acceptance in qualify(); never run unknown external rows.
            dep = 'asyncio' if name == 'scheduler' else 'inspect'
            missing = []
            for mod, row in modules.items():
                if row['provider'] == 'csharp_runtime' or mod == '__main__':
                    continue
                if mod == dep and row['provider'] is None and row['status'] == 'dependency_missing':
                    missing.append(mod)
                else:
                    failed.append('unapproved diagnostic provider ' + mod)
                    break
            else:
                save(dst / 'missing.json', missing)
            if not (dst / 'missing.json').exists():
                continue
            assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                           x.name in ('RyuPy.CPython.dll', 'cpython-provider.json') or
                           x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in out.rglob('*'))
            shutil.copytree(out, dst / '异 地')
        assert a['snapshot'](deps) == files
    assert not root.exists()
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    clean = runpy.run_path(str(Path(__file__).with_name('verify.py')))['clean']
    for name, (_, expected) in arms.items():
        dst = d / ('runtime-' + name)
        package = dst / '异 地/internal'
        if not package.exists():
            continue
        dll = package / (name + '.dll')
        assert sha((package / runtime.name).read_bytes()) == tools['trial']['runtime']
        env = dict(PATH='/missing', HOME=str(dst), DOTNET_ROOT=str(dotnet.parent), LC_ALL='C.UTF-8',
                   PYTHONPATH='/missing', PYTHONHOME='/missing')
        trace = dst / 'trace.txt'
        for arm, cmd in [('plain', [dotnet, dll]),
                         ('traced', [shutil.which('strace'), '-f', '-s', '4096', '-e', 'trace=%file,execve,execveat',
                                     '-o', trace, '--', dotnet, dll])]:
            p = run(dst, arm, cmd, cwd=dst, env=env)
            save(dst / (arm + '.json'), dict(exit=p.returncode, match=(p.returncode, p.stdout, p.stderr) ==
                                             (0, expected, b''), diagnostic_only=True, pe=sha(dll.read_bytes()),
                                             missing=json.loads((dst / 'missing.json').read_text())))
        if not clean(trace.read_bytes()):
            failed.append('trace ' + name)
    print('AnyIO frontier, not project support:', failed)
    assert not failed


if __name__ == '__main__':
    main()
