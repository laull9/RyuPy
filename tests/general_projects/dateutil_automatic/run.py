"""固定日期入口：只导入 dateutil；six 必须通过依赖元数据自动发现，且在搬迁后真实执行。"""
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
ENTRY = PROJECTS / 'entries/dateutil_sample.py'
SITE = Path('lib/python3.12/site-packages')
VERSIONS = {'python-dateutil': '2.9.0.post0', 'six': '1.16.0'}
PINS = {
    'python-dateutil': ('37dd54208da7e1cd875388217d5e00ebd4179249f90fb72437e91a35459a0ad3',
                        'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427'),
    'six': ('1e61c37477a1626458e36f7b1d82aa5c9b094fa4802892072e49de9c60c4c926',
            '8abb2f1d86890a2dfb989f9a77cfcfd3e47c2a354b01111771326f8aa26e0254'),
}


def digest(raw):
    return sha256(raw).hexdigest()


def locked(inputs):
    assert digest(ENTRY.read_bytes()) == '993a1294c5039724127b9587d1006550b451f1052c62ab6914d99e349a37afa5'
    wheels, files = {}, {}
    for name, version in VERSIONS.items():
        [row] = [r.split('\t') for r in (PROJECTS / 'lock.tsv').read_text().splitlines()
                 if r.startswith(name + '\t')]
        archive = inputs / f'{name}-{version}.tar.gz'
        wheels[name] = inputs / (name.replace('-', '_') + f'-{version}-py2.py3-none-any.whl')
        assert row[:4] == [name, version, archive.name, PINS[name][0]]
        assert (digest(archive.read_bytes()), digest(wheels[name].read_bytes())) == PINS[name]
        with tarfile.open(archive) as sd, zipfile.ZipFile(wheels[name]) as wh:
            source = {m.name.split('/', 1)[1].removeprefix('src/'): digest(sd.extractfile(m).read())
                      for m in sd if m.isfile() and ('/src/dateutil/' in m.name or m.name.endswith('/six.py'))}
            installed = {p: digest(wh.read(p)) for p in wh.namelist() if '.dist-info/' not in p}
            assert installed == source and len(source) == (1 if name == 'six' else 19)
            files[name] = source
    assert set(files['six']) == {'six.py'} and 'dateutil/zoneinfo/dateutil-zoneinfo.tar.gz' in files['python-dateutil']
    return wheels, files


def verify_files(site, files):
    assert not (site / 'dateutil').is_symlink() and not (site / 'six').exists()
    found = {}
    for path in [site / 'six.py', *(site / 'dateutil').rglob('*')]:
        assert not path.is_symlink()
        if path.is_file():
            found[path.relative_to(site).as_posix()] = digest(path.read_bytes())
    assert found == {**files['python-dateutil'], **files['six']}


def run(logs, tag, command, cwd, env, *, negative=False):
    result = execute(command, cwd=cwd, env=env, timeout=900 if tag.startswith('build-') else 240)
    (logs / (tag + '.out')).write_bytes(result.stdout)
    (logs / (tag + '.err')).write_bytes(result.stderr)
    (logs / (tag + '.exit')).write_text(str(result.returncode))
    print(tag, result.returncode, len(result.stdout), digest(result.stdout), flush=True)
    if negative:
        assert result.returncode != 0 and not result.stdout, tag
        return result.stderr
    return checked(result, tag)


def manifest(data, control, files, logs, arm):
    report = json.loads((data / 'cpython-provider.json').read_bytes())
    config = json.loads((data / 'ryupy-cpython.json').read_bytes())
    fields = ('rid', 'python_version', 'execution', 'entry_provider', 'entry_script', 'stdlib_provider',
              'delegated_local_modules', 'dependency_collection')
    evidence = {k: report[k] for k in fields}
    evidence['modules'] = {n: report['modules'][n] for n in ('dateutil', 'six')}
    (logs / (arm + '-manifest.json')).write_text(json.dumps(evidence, indent=2))
    assert (report['rid'], report['python_version']) == ('linux-x64', '3.12.13')
    assert report['stdlib_provider'] == 'cpython' and not report['delegated_local_modules']
    assert all(m['provider'] == 'cpython' for m in evidence['modules'].values())
    agency = 'cpython_delegated' if control else 'ryupy_compiled'
    assert report['execution'] == agency + '_entry' and report['entry_provider'] == agency + '_source'
    path = 'python/ryupy_entry/' + ENTRY.name if control else None
    assert config.get('entry_script') == report['entry_script'] == path
    scripts = [p for p in data.rglob(ENTRY.stem + '.*') if p.suffix in ('.py', '.pyc', '.pyo')]
    if control:
        assert scripts == [data / path] and (data / path).read_bytes() == ENTRY.read_bytes()
    else:
        assert not scripts and not (data / 'python/ryupy_entry').exists()
    collection = report['dependency_collection']
    assert collection['collector'] == 'static_metadata_record' and not collection['requirements']
    assert 'six' not in collection['dynamic_modules'] and not collection['source_includes']
    dists = collection['distributions']
    assert len(dists) == 2 and {d['name']: d['version'] for d in dists} == VERSIONS
    for dist in dists:
        assert dist['licenses'] and dist['source']['wheel_tags']
        assert dist['requires_dist'] == (['six >=1.5'] if dist['name'] == 'python-dateutil' else [])
        assert {p for p in dist['files'] if p.startswith('dateutil/') or p == 'six.py'} == set(files[dist['name']])
    verify_files(data / 'python' / SITE, files)


def witness(report, control):
    """固定发行中两层 parse 位于同一文件，按限定名和行号验证两者，不以标签证明 code 身份。"""
    audit = report['execution_audit']
    assert audit['enabled'] and audit['hook_installed'] and audit['finalized']
    assert not audit['complete'] and not audit['startup_complete'] and audit['python_version'] == '3.12.13'
    assert audit['dropped_frames'] == audit['coverage_failures'] == 0
    root = Path(report['shim_library']).parent
    frames = audit['frames']
    for phase in ('startup', 'runtime', 'shutdown'):
        assert sum(r['calls'] for r in frames if r['phase'] == phase) == audit[phase + '_frames']
    parser = report['module_paths']['dateutil.parser._parser']
    locations = sorted((r['qualname'], r['first_line'], r['calls']) for r in frames
                       if r['phase'] == 'runtime' and r['origin'] == 'python'
                       and r['file'] == parser and r['function'] == 'parse')
    assert locations == [('parse', 1270, 2), ('parser.parse', 572, 2)], locations
    for module, expected in {
        'dateutil.parser._parser': {'_parse': 2, '_build_naive': 2},
        'dateutil.relativedelta': {'__radd__': 1, '__add__': 1},
        'six': {'<module>': 1, 'add_metaclass': 3},
    }.items():
        path = report['module_paths'][module]
        assert Path(path).resolve() == root / 'python' / SITE / (module.replace('.', '/') + '.py')
        for function, calls in expected.items():
            assert sum(r['calls'] for r in frames if r['phase'] == 'runtime' and r['origin'] == 'python'
                       and r['file'] == path and r['function'] == function) == calls, (module, function)
    entry = str(root / 'python/ryupy_entry' / ENTRY.name)
    observed = [(r['phase'], r['origin'], r['file'], r['function'], r['calls']) for r in frames
                if r['origin'] != 'python' or Path(r['file']).name.startswith(ENTRY.stem + '.')]
    expected = []
    if control:
        assert report['module_paths']['__main__'] == entry
        expected = [('runtime', 'call_carrier_glue', '<external CPython call>', '<module>', 1),
                    ('runtime', 'python', entry, '<module>', 1),
                    ('runtime', 'call_carrier_glue', entry, '<module>', 6)]
    assert observed == expected, observed
    carriers = report['call_carriers']
    assert carriers['native_calls'] == (7 if control else 0) and carriers['pre_shutdown_gc'] is control
    assert not any(carriers[k] for k in ('native_live', 'managed_handles', 'code_origin_records', 'code_origin_active'))


def build(work, logs, cli, env, arm, files):
    control = arm == 'delegated-control'
    mode = 'onefile' if arm == 'onefile' else 'jit'
    out = work / ('out-' + arm)
    args = [] if mode == 'onefile' else ['--mode', 'jit']
    if control:
        args.append('--cpython-entry')
    result = run(logs, 'build-' + arm, [cli, work / 'app' / ENTRY.name, *args, '-o', out], work, env)
    manifest(provider_data(out, ENTRY.stem, mode), control, files, logs, arm)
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
        result = run(logs, tag, [exe], cwd, settings)
        assert result.stdout == oracle.stdout and not result.stderr and not any(cwd.iterdir())
        if arm == 'onefile':
            assert not any(temp.iterdir())
        if audit:
            report = inspect_host_report(path, temp if arm == 'onefile' else exe.parent / 'internal')
            witness(report, arm == 'delegated-control')
    if arm == 'jit':
        # 保留 dateutil 及两套元数据，只移除已搬迁的传递依赖代码。
        site = exe.parent / 'internal/python' / SITE
        assert site.resolve() == site and Path(report['module_paths']['six']) == site / 'six.py'
        (site / 'six.py').unlink()
        cwd = work / 'missing-runtime'
        cwd.mkdir()
        err = run(logs, 'missing-runtime', [exe], cwd, env, negative=True)
        assert b"ModuleNotFoundError: No module named 'six'" in err, err


def main(cli, seed, inputs, logs):
    if not __debug__ or rid() != 'linux-x64':
        raise SystemExit('需要 Linux x64 和断言')
    image_header(cli, rid())
    logs.mkdir()
    wheels, files = locked(inputs)
    (logs / 'locked.json').write_text(json.dumps(files, sort_keys=True))
    env = {k: v for k, v in environment().items() if not k.startswith(('CONDA', 'VIRTUAL_ENV'))}
    with tempfile.TemporaryDirectory(prefix='dates-auto-') as directory:
        work = Path(directory).resolve()
        assert not work.is_relative_to(ROOT)
        app, private = work / 'app', work / 'venv'
        app.mkdir()
        entry = app / ENTRY.name
        shutil.copy2(ENTRY, entry)
        assert not any((seed / SITE / p).exists() for p in ('dateutil', 'six.py', 'six'))
        shutil.copytree(seed, private, symlinks=True)
        py = private / 'bin/python'
        installer = ['uv', 'pip', 'install', '--no-cache', '--offline', '--no-deps', '--link-mode=copy', '--python', py]
        checked(execute([*installer, wheels['python-dateutil']], cwd=work, env=env), '安装日期包')
        active = dict(env, VIRTUAL_ENV=str(private))
        missing = work / 'out-missing'
        err = run(logs, 'missing-build', [cli, entry, '--mode', 'jit', '-o', missing], work, active, negative=True)
        assert '缺少传递依赖 six>=1.5，来源：python-dateutil==2.9.0.post0' in err.decode(), err
        if missing.exists():
            assert not list(missing.rglob(ENTRY.stem))
            shutil.rmtree(missing)
        checked(execute([*installer, wheels['six']], cwd=work, env=env), '补齐锁定依赖')
        verify_files(private / SITE, files)
        cwd = work / 'oracle'
        cwd.mkdir()
        checked(execute([py, '-IB', '-c', 'import dateutil, six, sys; from pathlib import Path; '
                         'assert sys.version_info[:3] == (3,12,13); root = Path(sys.argv[1]); '
                         'assert Path(dateutil.__file__).resolve() == root / "dateutil/__init__.py"; '
                         'assert Path(six.__file__).resolve() == root / "six.py"', private / SITE],
                        cwd=cwd, env=env), '原版包来源')
        oracle = run(logs, 'cp', [py, '-IB', entry], cwd, env)
        assert not oracle.stderr and not any(cwd.iterdir())
        assert oracle.stdout == b'2020-01-31T10:20:30\n2020-02-29\n2\n'
        products, errors = {}, []
        for arm in ('jit', 'onefile', 'delegated-control'):
            try:
                products[arm] = build(work, logs, cli, active, arm, files)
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
        print('仅自动兼容模式：日期入口编译，dateutil 和传递依赖 six 由 CPython 执行。')


if __name__ == '__main__':
    main(*(Path(p).absolute() for p in sys.argv[1:]))
