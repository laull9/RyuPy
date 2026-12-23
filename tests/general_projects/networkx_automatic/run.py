"""NetworkX 固定入口的自动环境验收：对照显式委派，仅编译入口两臂计入兼容模式。"""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import traceback
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'tests/cpython'), str(ROOT / 'tests/aot')]
from manifest_verify import image_header
from onefile_support import audit_onefile_output
from support import (built_product, check_generated_entry, checked, environment,
                     execute, inspect_host_report, provider_data, rid)

PROJECTS = ROOT / 'tests/projects'
ENTRY = PROJECTS / 'entries/networkx_sample.py'
SITE = Path('lib/python3.12/site-packages')
WHEEL = 'networkx-3.3-py3-none-any.whl'
WHEEL_SHA = '28575580c6ebdaf4505b22c6256a2b9de86b316dc63ba9e93abde3d78dfdbcf2'
SDIST_SHA = '0c127d8b2f4865f59ae9cb8aafcd60b5c70f3241ebd66f7defad7c4ab90126c9'
ENTRY_SHA = 'c3f37c255021e8236cbec71132ce2b09bcc2899c7cf18e5f52a91762271eb658'


def digest(data):
    return sha256(data).hexdigest()


def locked(inputs):
    """整包比较，包括 atlas 和上游测试资源；不以等版本号代替同源。"""
    assert digest(ENTRY.read_bytes()) == ENTRY_SHA
    [row] = [r.split('\t') for r in (PROJECTS / 'lock.tsv').read_text().splitlines()
             if r.startswith('networkx\t')]
    assert row[:4] == ['networkx', '3.3', 'networkx-3.3.tar.gz', SDIST_SHA]
    archive = inputs / row[2]
    wheel = inputs / WHEEL
    assert digest(archive.read_bytes()) == SDIST_SHA and digest(wheel.read_bytes()) == WHEEL_SHA
    with tarfile.open(archive) as sd, zipfile.ZipFile(wheel) as wh:
        source = {m.name.split('/', 1)[1]: digest(sd.extractfile(m).read()) for m in sd
                  if m.isfile() and m.name.startswith('networkx-3.3/networkx/')}
        files = {p: digest(wh.read(p)) for p in wh.namelist() if p.startswith('networkx/')}
        assert source == files and len(files) == 576 and sum(p.endswith('.py') for p in files) == 566
        assert set(wh.namelist()) - set(files) == {'networkx-3.3.dist-info/' + name for name in
            ('LICENSE.txt', 'METADATA', 'RECORD', 'WHEEL', 'entry_points.txt', 'top_level.txt')}
    return files


def verify_files(site, expected):
    found = {}
    assert not (site / 'networkx').is_symlink()
    for p in (site / 'networkx').rglob('*'):
        assert not p.is_symlink()
        if p.is_file():
            found[p.relative_to(site).as_posix()] = digest(p.read_bytes())
    assert found == expected, sorted(set(found.items()) ^ set(expected.items()))[:5]


def capture(logs, tag, command, cwd, env, timeout=240):
    result = execute(command, cwd=cwd, env=env, timeout=timeout)
    for suffix, raw in [('out', result.stdout), ('err', result.stderr)]:
        (logs / f'{tag}.{suffix}').write_bytes(raw)
    (logs / f'{tag}.exit').write_text(str(result.returncode))
    print(tag, result.returncode, len(result.stdout), digest(result.stdout), flush=True)
    return result


def build(cli, work, logs, env, arm, files):
    delegated = arm == 'delegated-control'
    mode = 'onefile' if arm == 'onefile' else 'jit'
    entry = work / 'app' / ENTRY.name
    out = work / ('out-' + arm)
    options = [] if mode == 'onefile' else ['--mode', 'jit']
    if delegated:
        options.append('--cpython-entry')
    result = capture(logs, arm + '-build', [cli, entry, *options, '-o', out], work, env, 900)
    checked(result, arm)
    data = provider_data(out, ENTRY.stem, mode)
    report = json.loads((data / 'cpython-provider.json').read_bytes())
    config = json.loads((data / 'ryupy-cpython.json').read_bytes())
    keys = ('rid', 'python_version', 'execution', 'entry_provider', 'entry_script',
            'stdlib_provider', 'delegated_local_modules', 'dependency_collection')
    evidence = {k: report[k] for k in keys}
    evidence['networkx'] = report['modules']['networkx']
    (logs / (arm + '-manifest.json')).write_text(json.dumps(evidence, indent=2))
    assert (report['rid'], report['python_version']) == ('linux-x64', '3.12.13')
    assert report['stdlib_provider'] == evidence['networkx']['provider'] == 'cpython'
    assert not report['delegated_local_modules'] and not report['dependency_downloads_at_runtime']
    provider = 'cpython_delegated' if delegated else 'ryupy_compiled'
    assert report['execution'] == provider + '_entry' and report['entry_provider'] == provider + '_source'
    path = 'python/ryupy_entry/' + ENTRY.name if delegated else None
    assert config.get('entry_script') == report['entry_script'] == path
    scripts = [p for p in data.rglob(ENTRY.stem + '.*') if p.suffix in ('.py', '.pyc', '.pyo')]
    if delegated:
        assert scripts == [data / path] and (data / path).read_bytes() == ENTRY.read_bytes()
    else:
        assert not scripts and not (data / 'python/ryupy_entry').exists()
    [dist] = report['dependency_collection']['distributions']
    assert (dist['name'], dist['version']) == ('networkx', '3.3')
    assert dist['licenses'] and dist['source']['wheel_tags']
    assert set(files) == {p for p in dist['files'] if p.startswith('networkx/')}
    verify_files(data / 'python' / SITE, files)
    moved = work / ('异地 执行 ' + arm)
    if mode == 'onefile':
        exe = audit_onefile_output(out, ENTRY.stem)
        check_generated_entry(result.stderr, exe)
        moved.mkdir()
        shutil.copy2(exe, moved)
    else:
        product = built_product(result.stderr, out, ENTRY.stem, mode)
        exe = product.entry
        shutil.copytree(product.root, moved, symlinks=True)
    assert not exe.is_symlink()
    image_header(moved / exe.name, rid())
    shutil.rmtree(out)
    return moved / exe.name


def witness(report, delegated):
    """部分帧审计不是全覆盖。真实算法必须执行；另由显式委派对照验证能发现入口帧。"""
    audit = report['execution_audit']
    assert audit['enabled'] and audit['hook_installed'] and audit['finalized']
    assert not audit['complete'] and not audit['startup_complete']
    assert audit['python_version'] == '3.12.13'
    assert audit['dropped_frames'] == audit['coverage_failures'] == 0
    site = Path(report['shim_library']).resolve().parent / 'python' / SITE
    modules = report['module_paths']
    frames = audit['frames']
    for module, functions in {
        'classes.graph': {'add_edge': 2, 'nodes': 1, 'edges': 1, 'degree': 1},
        'algorithms.shortest_paths.generic': {'shortest_path': 1},
        'algorithms.shortest_paths.unweighted': {'bidirectional_shortest_path': 1, '_bidirectional_pred_succ': 1},
    }.items():
        path = modules['networkx.' + module]
        assert Path(path).resolve() == site / 'networkx' / (module.replace('.', '/') + '.py')
        for function, calls in functions.items():
            seen = sum(r['calls'] for r in frames if r['phase'] == 'runtime' and r['origin'] == 'python'
                       and r['file'] == path and r['function'] == function)
            assert seen == calls, (module, function, seen, calls)
    assert Path(modules['networkx']).resolve() == site / 'networkx/__init__.py'
    entry = str(Path(report['shim_library']).parent / 'python/ryupy_entry' / ENTRY.name)
    rows = [(r['phase'], r['origin'], r['file'], r['function'], r['calls']) for r in frames
            if r['origin'] != 'python' or Path(r['file']).name.startswith(ENTRY.stem + '.')]
    expected = []
    if delegated:
        assert modules['__main__'] == entry
        expected = [('runtime', 'call_carrier_glue', '<external CPython call>', '<module>', 1),
                    ('runtime', 'python', entry, '<module>', 1),
                    ('runtime', 'call_carrier_glue', entry, '<module>', 6)]
    assert rows == expected, rows
    carriers = report['call_carriers']
    assert carriers['native_calls'] == (7 if delegated else 0) and carriers['pre_shutdown_gc'] is delegated
    assert not any(carriers[k] for k in ('native_live', 'managed_handles', 'code_origin_records', 'code_origin_active'))
    return site


def exercise(work, logs, env, arm, exe, oracle):
    temp = work / ('tmp-' + arm)
    temp.mkdir()
    env = dict(env, TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp))
    for audit in (False, True):
        tag = arm + ('-audit' if audit else '-plain')
        cwd = work / tag
        cwd.mkdir()
        settings = dict(env)
        path = logs / (tag + '.json')
        if audit:
            settings.update(RYUPY_CPYTHON_REPORT=str(path), RYUPY_CPYTHON_EXECUTION_AUDIT='1')
        result = checked(capture(logs, tag, [exe], cwd, settings), tag)
        assert result.stdout == oracle.stdout and result.stderr == oracle.stderr and not any(cwd.iterdir())
        if arm == 'onefile':
            assert not any(temp.iterdir())
        if audit:
            report = inspect_host_report(path, temp if arm == 'onefile' else exe.parent / 'internal')
            site = witness(report, arm == 'delegated-control')
    if arm == 'jit':
        # 只删除临时搬迁副本中的包；不可借用其他臂、原 venv 或环境中的同名模块。
        assert site.resolve() == exe.parent / 'internal/python' / SITE
        shutil.rmtree(site / 'networkx')
        cwd = work / 'missing'
        cwd.mkdir()
        bad = capture(logs, 'missing', [exe], cwd, env)
        assert bad.returncode and not bad.stdout and b"ModuleNotFoundError: No module named 'networkx'" in bad.stderr


def main(cli, seed, inputs, logs):
    if not __debug__ or rid() != 'linux-x64':
        raise SystemExit('需要 Linux x64 并启用断言')
    image_header(cli, rid())
    logs.mkdir()
    files = locked(inputs)
    (logs / 'locked.json').write_text(json.dumps(files, sort_keys=True))
    env = {k: v for k, v in environment().items() if not k.startswith(('CONDA', 'VIRTUAL_ENV'))}
    with tempfile.TemporaryDirectory(prefix='nx-auto-') as directory:
        work = Path(directory).resolve()
        assert not work.is_relative_to(ROOT)
        app = work / 'app'
        app.mkdir()
        entry = app / ENTRY.name
        shutil.copy2(ENTRY, entry)
        private = work / 'venv'
        assert not (seed / SITE / 'networkx').exists()
        shutil.copytree(seed, private, symlinks=True)
        py = private / 'bin/python'
        checked(execute(['uv', 'pip', 'install', '--no-cache', '--offline', '--no-deps', '--link-mode=copy',
                         '--python', py, inputs / WHEEL], cwd=work, env=env), '安装原版轮子')
        verify_files(private / SITE, files)
        cwd = work / 'oracle'
        cwd.mkdir()
        checked(execute([py, '-IB', '-c', 'import sys, networkx as nx; from pathlib import Path; '
                         'assert sys.version_info[:3] == (3,12,13) and nx.__version__ == "3.3"; '
                         'assert Path(nx.__file__).resolve() == Path(sys.argv[1])', private / SITE / 'networkx/__init__.py'],
                        cwd=cwd, env=env), '版本与来源')
        oracle = checked(capture(logs, 'cp', [py, '-IB', entry], cwd, env), 'CPython')
        assert not oracle.stderr and not any(cwd.iterdir())
        assert digest(oracle.stdout) == '545e92bed156bbaf5ee36d9477441c7c734d03fc6f44017d5f642e878a5961b6'
        products, errors = {}, []
        for arm in ('jit', 'onefile', 'delegated-control'):
            try:
                products[arm] = build(cli, work, logs, dict(env, VIRTUAL_ENV=str(private)), arm, files)
            except Exception:
                errors.append((arm, 'build', traceback.format_exc()[-4000:]))
                shutil.rmtree(work / ('out-' + arm), ignore_errors=True)
        assert entry.read_bytes() == ENTRY.read_bytes() and not list(work.glob('out-*'))
        shutil.rmtree(app)
        shutil.rmtree(private)
        empty = work / 'empty'
        empty.mkdir()
        env.update(PATH=str(empty), PYTHONHOME=str(work / 'absent'), PYTHONPATH=str(work / 'missing-site'))
        for arm, exe in products.items():
            try:
                exercise(work, logs, env, arm, exe, oracle)
            except Exception:
                errors.append((arm, 'run', traceback.format_exc()[-4000:]))
        if errors:
            raise AssertionError(errors)
        print('仅自动兼容：JIT 与默认单文件编译原入口，NetworkX 和标准库由 CPython 执行。')


if __name__ == '__main__':
    main(*(Path(p).absolute() for p in sys.argv[1:]))
