"""CP and native diagnostic on original immutable wheel members; never substitutes loaders."""
import ast
import base64
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zipfile

HERE = Path(__file__).resolve().parent
ENTRY = HERE / 'narrow.py'
SOURCE = '5d170d2010ff1616b1f96218ed153ae3cab289d3790197abe48da8ecdd1cf51a'
ORACLE = '9adfa4a7ac3f78ac9161e8d46563188e671c053c1d364a365e24a533bb85f0b5'
LOCK = """anyio 4.16.0 46 46046745d7052e98a5573d550c5c2aac0f8a83ea820fc54e20763eefc966cea9 b184ac9cd097e2bb7f90d42799346cc91c276095d000d95d7f7ddd407d0c887e
idna 3.20 10 4dcdc6346da242cb23c973760a6646d24d46cf35ef1ad43ea82c8f61b5b0a391 dbd8c14c1e4ca1e0c9824a6dbc7cbbf78884f38eb52d91148cd3025f671e4b85
typing_extensions 4.16.0 1 b6534cb51be53cc23c5b319ca79ebc4acf4d0f74d71be11b3d0f824d47852e5e b05084ca1d50879865178d9fff9fabeab61bdfb1f361bfbde95421ffc8f9be46"""
WHEELS = """c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026 https://files.pythonhosted.org/packages/a9/16/7757fb84c819accc7d7e9af5291b261e4abb8627ee040f99e7d35ef2457a/anyio-4.16.0-py3-none-any.whl
ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c https://files.pythonhosted.org/packages/58/a2/bb081bab032533a855d44de1d56f8e8426114ff1ba5d1f07a438a0a654f8/idna-3.20-py3-none-any.whl
481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8 https://files.pythonhosted.org/packages/49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl"""


def save(file, obj):
    file.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(dest, name, argv, *, timeout=60, env=None, cwd=None):
    args = list(map(str, argv))
    save(dest / (name + '.argv.json'), args)
    try:
        p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        p = subprocess.CompletedProcess(args, 124, exc.stdout or b'', exc.stderr or b'')
    (dest / (name + '.stdout')).write_bytes(p.stdout)
    (dest / (name + '.stderr')).write_bytes(p.stderr)
    (dest / (name + '.exit')).write_text(str(p.returncode))
    return p


def wheel_lock():
    for row, package in zip(WHEELS.splitlines(), LOCK.splitlines(), strict=True):
        expected, url = row.split()
        name, version, count, tree, metadata = package.split()
        assert url.rsplit('/', 1)[1] == f'{name}-{version}-py3-none-any.whl'
        yield name, version, int(count), tree, metadata, expected, url


def acquire(wheels, dest):
    wheels.mkdir()
    (dest / 'wheel-lock.txt').write_text(WHEELS + '\n' + LOCK + '\n')
    for name, version, _, _, _, expected, url in wheel_lock():
        path = wheels / Path(url).name
        p = run(dest, 'get-' + name, ['curl', '--proto', '=https', '-fsS', '--retry', '3', '--max-time',
                                      '60', '-o', path, url], timeout=270)
        p.check_returncode()
        actual = sha(path.read_bytes())
        (dest / (name + '.sha256')).write_text(actual + '  ' + path.name + '\n')
        assert actual == expected, (name, version, actual)
        path.chmod(0o444)


def unpack(wheels, root):
    """No pip install, rewrites or import-time patching. Stage exactly original wheel bytes."""
    root.mkdir()
    for name, version, count, tree, metadata, expected, url in wheel_lock():
        path = wheels / Path(url).name
        assert not path.is_symlink() and sha(path.read_bytes()) == expected
        info = f'{name}-{version}.dist-info/'
        with zipfile.ZipFile(path) as z:
            rows = list(csv.reader(z.read(info + 'RECORD').decode().splitlines()))
            assert len(set(z.namelist())) == len(z.namelist())
            files = {e.filename for e in z.infolist() if not e.is_dir()}
            assert {r[0] for r in rows} == files and len(rows) == len(files)
            src = {}
            for member, checksum, size in rows:
                p = Path(member)
                assert p.as_posix() == member and not p.is_absolute() and '..' not in p.parts
                assert member.startswith((info, name + '/')) or member == name + '.py'
                assert p.suffix.lower() not in {'.so', '.pyd', '.pth', '.pyc', '.pyo', '.pyz'}
                raw = z.read(member)
                if member != info + 'RECORD':
                    encoded = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b'=').decode()
                    assert checksum == 'sha256=' + encoded and int(size) == len(raw)
                file = root / p
                file.parent.mkdir(exist_ok=True, parents=True)
                with file.open('xb') as f:
                    f.write(raw)
                file.chmod(0o444)
                if member.endswith('.py'):
                    src[member] = sha(raw)
            assert len(src) == count and sha(json.dumps(src, sort_keys=True).encode()) == tree
            assert sha((root / info / 'METADATA').read_bytes()) == metadata
    return snapshot(root)


def snapshot(root):
    assert root.is_dir() and not root.is_symlink()
    paths = list(root.rglob('*'))
    assert not any(p.is_symlink() for p in paths)
    files = {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in paths if p.is_file()}
    assert all((root / p).stat().st_mode & 0o222 == 0 for p in files)
    return files


def references(wheels, dest, cp12, cp13):
    with tempfile.TemporaryDirectory(dir=wheels.parent) as td:
        root = Path(td) / 'packages'
        locked = unpack(wheels, root)
        save(dest / 'members.json', locked)
        observed = {}
        for py, version in ((cp12, '3.12.13'), (cp13, '3.13.3')):
            for mode in ('source', 'pyc'):
                for traced in (False, True):
                    opts = (['--pyc'] if mode == 'pyc' else []) + (['--trace'] if traced else [])
                    label = version + '-' + mode + ('-trace' if traced else '')
                    proc = run(dest, label, [py, '-IBS', HERE / 'check.py', ENTRY, *opts],
                               cwd=td, env=dict(os.environ, P=str(root)))
                    proc.check_returncode()
                    lines = proc.stdout.decode().splitlines()
                    assert not proc.stderr and lines[0] == f'python {version} files 46 {LOCK.split()[3]}'
                    assert sha(('\n'.join(lines[1:3]) + '\n').encode()) == ORACLE
                    count = 29 if mode == 'source' else 41
                    assert lines[3] == f'mode {mode} modules {count} fileio {mode == "pyc"} owner anyio'
                    names = lines[4].removeprefix('names ').split(',')
                    assert 'anyio._backends._asyncio' in names and 'anyio._core._concurrency_utils' in names
                    assert observed.setdefault(mode, names) == names
                    if traced:
                        assert lines[-1] == 'real scheduler task and stream code observed'
                        lazy, = (line for line in lines if line.startswith('anyio._lazyimport '))
                        hits = set(ast.literal_eval(lazy.split(' ', 1)[1]))
                        assert 116 in hits and (120 in hits) == (mode == 'source')
                        assert (118 in hits) == (mode == 'pyc')
        assert snapshot(root) == locked
        save(dest / 'reference-modules.json', observed)


def classification(code, raw):
    # Keep exact text even when signal, environment, resolver or multiple diagnoses are ambiguous.
    lines = raw.decode(errors='replace').splitlines()
    stages = [x for x in lines if x.startswith('[ryupy-stage] ')]
    errors = [x for x in lines if not x.startswith('[ryupy-stage] ')]
    text = '\n'.join(errors)
    if not code:
        kind = 'BUILT_NOT_VERIFIED'
    elif code in (124, 126, 127, 137) or code < 0 or re.search(
            r'No space left|Permission denied|out of memory|error (?:NU|NETSDK|MSB)\d+|panicked at', text, re.I):
        kind = 'TOOL_OR_RESOURCE_FAILURE'
    elif re.search(r'No such file|No module named|ModuleNotFoundError|cannot find module|module not found|'
                   r'找不到模块|无法解析模块|未找到模块|找不到文件|模块路径|缺少源码|未找到源码|父包未找到|同名遮蔽', text, re.I):
        kind = 'FINDER_OR_PATH_REVIEW'
    elif stages and re.search(r'\bE\d{4}\b', text):
        kind = 'BUILD_BLOCKED'
    else:
        kind = 'UNCLASSIFIED_FAILURE'
    return dict(status=kind, exit=code, last_stage=stages[-1:] or None, marker_count=len(stages),
                first_lines=errors[:20], stderr_sha256=sha(raw))


def compile_case(tool, src, deps, out, d, flags):
    p = run(d, 'build', [tool, '--native', 'build', src, '-I', deps, '--diagnostic-stages', '-o', out, *flags],
            timeout=1200 if flags else 240)
    info = classification(p.returncode, p.stderr)
    save(d / 'build.json', dict(info, source_sha256=sha(src.read_bytes()), source=str(src)))
    print(d.name, info['status'], p.returncode, info['last_stage'], flush=True)
    return p


def controls(tool, base, deps, dest):
    for name, source in {
        'cold': 'import anyio\nprint(anyio.__name__)\n',
        'resolve': 'import anyio\nprint(anyio.as_completed.__module__)\n',
        'scheduler': 'import asyncio\nasync def main():\n    await asyncio.sleep(0)\nasyncio.run(main())\n',
        'inspect_api': 'from inspect import getsource, iscoroutine, getcoroutinestate\nprint("bound")\n',
    }.items():
        d = dest / name
        d.mkdir()
        f = base / (name + '.py')
        f.write_text(source)
        compile_case(tool, f, deps, base / name, d, [])


def jit(d, app, embedded):
    dll = app / 'internal/narrow.dll'
    runtime = app / 'internal/RyuPy.Runtime.dll'
    assert sha(runtime.read_bytes()) == embedded and dll.read_bytes()[:2] == b'MZ'
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    env = dict(PATH='/missing', HOME=str(d), DOTNET_ROOT=str(dotnet.parent),
               PYTHONPATH='/missing', PYTHONHOME='/missing', LC_ALL='C.UTF-8')
    for name in ('plain', 'traced'):
        trace = d / 'trace.txt'
        argv = [dotnet, dll]
        if name == 'traced':
            argv = [shutil.which('strace'), '-f', '-s', '4096',
                    '-e', 'trace=%file,execve,execveat', '-o', trace, '--', *argv]
        p = run(d, name, argv, cwd=d, env=env)
        if (p.returncode, p.stderr, sha(p.stdout)) != (0, b'', ORACLE):
            reason = 'RUNTIME_IMPORT_OR_FINDER' if re.search(rb'ModuleNotFoundError|ImportError', p.stderr) else 'RUNTIME_DRIFT'
            save(d / 'failure.json', dict(status=reason, arm=name, exit=p.returncode))
            raise RuntimeError((name, reason))
    text = trace.read_bytes().lower()
    assert text.count(b'execve(') == 1 and b'execveat(' not in text
    assert not re.search(rb'libpython|ryupy\.cpython|cpython-provider\.json|\.py[coz]?"', text)
    return {'PE': sha(dll.read_bytes()), 'runtime': embedded}


def qualify(mode, tools, evidence, wheels, aot):
    from benchlib.artifact import verified_native
    from manifest_verify import verify_manifest
    tool = tools / 'debug/ryupy'
    runtime, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    embedded = sha(runtime.read_bytes())
    assert embedded == sha((evidence / 'trial/原样 搬迁/internal/RyuPy.Runtime.dll').read_bytes())
    d = evidence / ('anyio-' + mode)
    d.mkdir()
    flags = {'jit': [], 'directory': ['--aot'], 'onefile': ['--onefile']}[mode]
    # The pinned AOT verifier expects a minimal.dll/worker *filename*. Never use its toy source.
    stem = 'minimal' if flags else 'narrow'
    moved = d / '只读 搬迁'
    info = dict(mode=mode, command_source=SOURCE, expected=ORACLE, runtime=embedded, compiler=sha(tool.read_bytes()))
    with tempfile.TemporaryDirectory(dir=wheels.parent) as folder:
        root = Path(folder)
        deps, src, out = root / 'packages', root / (stem + '.py'), root / 'out'
        files = unpack(wheels, deps)
        assert files == json.loads((evidence / 'members.json').read_text())
        src.write_bytes(ENTRY.read_bytes())
        src.chmod(0o444)
        assert sha(src.read_bytes()) == SOURCE
        save(d / 'inputs.json', dict(info, entry=str(src), original_root=str(deps)))
        result = compile_case(tool, src, deps, out, d, flags)
        plans = list(out.rglob(stem + '.source-plan.json'))
        for i, path in enumerate(plans):
            shutil.copyfile(path, d / f'source-plan-{i}.json')
        assert snapshot(deps) == files and sha(src.read_bytes()) == SOURCE, 'source drift'
        if result.returncode:
            if not flags:
                controls(tool, root, deps, evidence)
                assert snapshot(deps) == files
            raise RuntimeError((mode, classification(result.returncode, result.stderr)['status'], 'see build.stderr'))
        plan, = plans
        modules = json.loads(plan.read_bytes())['modules']
        assert modules['__main__']['provider'] == 'user_source'
        assert Path(modules['__main__']['source']).resolve() == src
        names = json.loads((evidence / 'reference-modules.json').read_text())['source']
        missing = []
        for name in names:
            if name not in modules:
                missing.append(name)
                continue
            row = modules[name]
            assert row['provider'] == 'user_source', (name, row)
            path = Path(row['source']).resolve(strict=True)
            key = path.relative_to(deps).as_posix()
            base = name.replace('.', '/')
            assert key in (base + '.py', base + '/__init__.py') and sha(path.read_bytes()) == files[key]
        save(d / 'closure.json', {'missing_static_owners': missing, 'expected': names})
        if not flags:
            assert not any(p.is_symlink() or p.name.lower().startswith('libpython') or
                           p.name in ('RyuPy.CPython.dll', 'cpython-provider.json') or
                           p.suffix.lower() in ('.py', '.pyc', '.pyo', '.pyz') for p in out.rglob('*'))
            shutil.copytree(out, moved)
        else:
            single = mode == 'onefile'
            entry = verified_native(out, SimpleNamespace(name=stem), result.stderr,
                                    mode='onefile' if single else 'standalone')
            dist = out / 'minimal.dist'
            worker = dist / stem
            aot['validate_tree'](dist)
            save(d / 'manifest.json', verify_manifest(dist, worker, 'linux-x64', '10.0.404'))
            info.update(aot['ilc'](out / 'minimal.build', runtime, d))
            if single:
                assert entry == out / 'minimal.onefile/minimal' and list(entry.parent.iterdir()) == [entry]
                assert sha(entry.read_bytes()) != sha(worker.read_bytes())
                aot['validate_tree'](entry.parent)
            else:
                assert entry == worker
            shutil.copytree(entry.parent, moved)
            info.update(worker=sha(worker.read_bytes()), launcher=sha(entry.read_bytes()))
            assert sha((moved / stem).read_bytes()) == info['launcher']
    assert not root.exists(), 'original dependency path still present'
    if not flags:
        info.update(jit(d, moved, embedded))
    else:
        info.update(aot['run_app'](d, moved / stem, ORACLE, info['worker'], single))
        assert sha((moved / stem).read_bytes()) == info['launcher']
    assert not missing, ('incomplete static closure evidence', missing)
    save(d / 'observed-match.json', info)
    print(mode, 'output and static ownership checks only; not a dynamic coverage certificate', flush=True)


def main():
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ and sha(ENTRY.read_bytes()) == SOURCE
    _, step, output, target, helper, cp12, cp13 = sys.argv
    evidence, tools = Path(output).resolve(), Path(target).resolve()
    wheels = tools.parent / 'wheels'
    if step == 'reference':
        acquire(wheels, evidence)
        references(wheels, evidence, cp12, cp13)
        return
    assert step == 'native'
    assert sha(Path(helper).read_bytes()) == '628fb4230dcb703f944bcaaf527cf4ca4954fc6b8292cdcdfc3880f8089da1fb'
    aot = runpy.run_path(helper)
    sys.path.insert(0, str(Path.cwd() / 'tests'))
    for mode in ('jit', 'directory', 'onefile'):
        try:
            qualify(mode, tools, evidence, wheels, aot)
        except Exception as exc:
            save(evidence / 'stopped.json', dict(mode=mode, exception=type(exc).__name__, reason=str(exc)))
            raise


if __name__ == '__main__':
    main()
