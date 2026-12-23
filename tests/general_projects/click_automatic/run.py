"""原 Click 固定入口：自动环境 JIT 和默认单文件，对照显式委派入口的真实执行帧。"""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import tempfile
import traceback

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'tests/cpython'), str(ROOT / 'tests/aot')]
from manifest_verify import image_header
from onefile_support import audit_onefile_output
from support import (built_product, check_generated_entry, checked, environment,
                     execute, inspect_host_report, provider_data, rid)

ENTRY = ROOT / 'tests/projects/entries/click_sample.py'
ENTRY_SHA = '24188f49ee6c51fc3fec0e9e0eb295ba5163005fcb9c46f61d9df6bea1667eb9'
SITE = Path('lib/python3.12/site-packages')
# lock.tsv 的 click-8.1.7.tar.gz (ca9853ad…)，src/click 全部 16 个源码文件。
PY_TREE = 'e0e6dc1b07da40c11cf6ffbea817c9f0cb4699d7ffd0e55230716d47ad456945'


def sources(directory):
    files = {p.relative_to(directory).as_posix(): sha256(p.read_bytes()).hexdigest()
             for p in directory.rglob('*.py')}
    assert len(files) == 16 and sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() == PY_TREE
    return files


def record(logs, tag, result):
    for suffix, value in [('out', result.stdout), ('err', result.stderr)]:
        (logs / f'{tag}.{suffix}').write_bytes(value)
    (logs / f'{tag}.exit').write_text(str(result.returncode))
    print(tag, result.returncode, len(result.stdout), sha256(result.stdout).hexdigest(), flush=True)
    return result


def build(work, cli, env, arm, logs):
    """业务入口、应用目录与三方轮子完全相同；仅对照臂允许委派入口。"""
    delegated = arm == 'delegated'
    mode = 'onefile' if arm == 'onefile' else 'jit'
    options = [] if mode == 'onefile' else ['--mode', mode]
    if delegated:
        options.append('--cpython-entry')
    out = work / ('out-' + arm)
    entry = work / 'app' / ENTRY.name
    built = checked(execute([cli, entry, *options, '-o', out], cwd=work, env=env, timeout=900), arm)
    data = provider_data(out, entry.stem, mode)
    report = json.loads((data / 'cpython-provider.json').read_text())
    assert (report['rid'], report['python_version']) == ('linux-x64', '3.12.13')
    assert report['stdlib_provider'] == report['modules']['click']['provider'] == 'cpython'
    assert not report['delegated_local_modules']
    provider = 'cpython_delegated' if delegated else 'ryupy_compiled'
    assert report['execution'] == provider + '_entry' and report['entry_provider'] == provider + '_source'
    if delegated:
        assert report['entry_script'] == 'python/ryupy_entry/' + ENTRY.name
        assert (data / report['entry_script']).read_bytes() == ENTRY.read_bytes()
    else:
        assert report['entry_script'] is None and not list(data.rglob(ENTRY.name))
    selected = report['dependency_collection']['distributions']
    assert [(d['name'], d['version']) for d in selected] == [('click', '8.1.7')]
    assert selected[0]['licenses'] and selected[0]['source']['wheel_tags']
    files = sources(data / 'python' / SITE / 'click')
    assert {'click/' + s for s in files} <= set(selected[0]['files'])
    keys = ('rid', 'python_version', 'execution', 'stdlib_provider', 'entry_provider', 'entry_script')
    evidence = {k: report[k] for k in keys}
    evidence.update(click=report['modules']['click'], sources=files)
    (logs / (arm + '-build.json')).write_text(json.dumps(evidence, indent=2))
    moved = work / ('搬迁 空格 ' + arm)
    if mode == 'onefile':
        exe = audit_onefile_output(out, entry.stem)
        check_generated_entry(built.stderr, exe)
        moved.mkdir()
        shutil.copy2(exe, moved)
    else:
        product = built_product(built.stderr, out, entry.stem, mode)
        exe = product.entry
        shutil.copytree(product.root, moved, symlinks=True)
    image_header(moved / exe.name, rid())
    shutil.rmtree(out)
    return moved / exe.name


def witness(report, delegated):
    """PEP 523 是部分覆盖，必须同时通过实际输出、来源、入口声明和阳性对照。"""
    audit = report['execution_audit']
    assert audit['enabled'] and audit['hook_installed'] and audit['finalized']
    assert not audit['complete'] and not audit['startup_complete']
    assert audit['python_version'] == '3.12.13'
    assert audit['dropped_frames'] == audit['coverage_failures'] == 0
    rows = audit['frames']
    for module, name, count in [('click.core', 'main', 1), ('click.core', 'invoke', 2),
                                ('click.utils', 'echo', 2)]:
        path = report['module_paths'][module]
        assert sum(r['calls'] for r in rows if r['phase'] == 'runtime' and
                   r['origin'] == 'python' and r['file'] == path and r['function'] == name) == count, (module, name)
    # 原生胶水也借用 __main__.__file__，必须按 C0 的 code 身份区分，不能只看路径。
    # 仅显式委派有一次外部调用，以及 FinishExit 的两次取流、两次取 flush 和两次调用。
    # 这里锁定当前退出合同：任何新增胶水、重入或真实入口重复执行均须重新审查。
    glue = 'call_carrier_glue'
    entry = str(Path(report['shim_library']).parent / 'python/ryupy_entry' / ENTRY.name)
    expected = []
    if delegated:
        assert report['module_paths']['__main__'] == entry
        expected = [
            ('runtime', glue, '<external CPython call>', '<module>', 1),
            ('runtime', 'python', entry, '<module>', 1),
            ('runtime', 'python', entry, 'greet', 1),
            ('runtime', glue, entry, '<module>', 6),
        ]
    observed = [(r['phase'], r['origin'], r['file'], r['function'], r['calls']) for r in rows
                if r['origin'] != 'python' or Path(r['file']).name == ENTRY.name or r['function'] == 'greet']
    assert observed == expected, observed
    carriers = report['call_carriers']
    assert carriers['native_calls'] == (7 if delegated else 0), carriers
    assert carriers['pre_shutdown_gc'] is delegated, carriers
    assert all(carriers[k] == 0 for k in ('native_live', 'managed_handles', 'code_origin_records',
                                          'code_origin_active')), carriers


def run(work, logs, env, expected, arm, exe):
    temp = work / ('tmp-' + arm)
    temp.mkdir()
    env = dict(env, TMPDIR=str(temp), TMP=str(temp), TEMP=str(temp))
    # 先在未开启任何观测选项的真实用户路径执行，再独立核实帧和依赖。
    for audit in (False, True):
        tag = arm + ('-audit' if audit else '-plain')
        cwd = work / tag
        cwd.mkdir()
        settings = dict(env)
        report_path = logs / (tag + '.json')
        if audit:
            settings.update(RYUPY_CPYTHON_REPORT=str(report_path), RYUPY_CPYTHON_EXECUTION_AUDIT='1')
        result = checked(record(logs, tag, execute([exe], cwd=cwd, env=settings)), tag)
        assert result.stdout == expected.stdout and result.stderr == expected.stderr
        assert not any(cwd.iterdir())
        if arm == 'onefile':
            assert not any(temp.iterdir())
        if audit:
            root = temp if arm == 'onefile' else exe.parent / 'internal'
            report = inspect_host_report(report_path, root)
            site = Path(report['shim_library']).resolve().parent / 'python' / SITE / 'click'
            for name in ('click', 'click.core', 'click._compat', 'click.utils', 'click.decorators'):
                leaf = name.partition('.')[2] or '__init__'
                assert Path(report['module_paths'][name]).resolve() == site / (leaf + '.py')
            witness(report, arm == 'delegated')
    if arm == 'jit':
        # 仅移走搬迁副本的真实 click 包；不允许借用原环境或残留编译产物。
        site.rename(work / 'parked-click')
        cwd = work / 'missing'
        cwd.mkdir()
        bad = record(logs, 'missing', execute([exe], cwd=cwd, env=env))
        assert bad.returncode != 0 and not bad.stdout
        assert b"ModuleNotFoundError: No module named 'click'" in bad.stderr, bad.stderr


def main(cli, venv, logs):
    if not __debug__ or rid() != 'linux-x64':
        raise SystemExit('需要 Linux x64 且必须启用断言')
    logs.mkdir()
    image_header(cli, rid())
    assert sha256(ENTRY.read_bytes()).hexdigest() == ENTRY_SHA
    env = {k: v for k, v in environment().items() if not k.startswith(('VIRTUAL_ENV', 'CONDA'))}
    with tempfile.TemporaryDirectory(prefix='click-real-') as directory:
        work = Path(directory).resolve()
        assert not work.is_relative_to(ROOT)
        app = work / 'app'
        app.mkdir()
        entry = app / ENTRY.name
        shutil.copy2(ENTRY, entry)
        private = work / 'venv'
        shutil.copytree(venv, private, symlinks=True)
        sources(private / SITE / 'click')
        python = private / 'bin/python'
        cwd = work / 'oracle'
        cwd.mkdir()
        checked(execute([python, '-IB', '-c', 'import sys, click; assert sys.version_info[:3] == '
                         '(3,12,13) and click.__version__ == "8.1.7"'], cwd=cwd, env=env), '版本')
        oracle = record(logs, 'cp', execute([python, '-IB', entry], cwd=cwd, env=env))
        assert not oracle.returncode and not oracle.stderr and not any(cwd.iterdir())
        assert oracle.stdout == b'hello world\nhello world\ngreet\n'
        products = {}
        errors = []
        for arm in ('jit', 'onefile', 'delegated'):
            try:
                products[arm] = build(work, cli, dict(env, VIRTUAL_ENV=str(private)), arm, logs)
            except Exception:
                errors.append((arm, 'build', traceback.format_exc()[-4000:]))
        assert entry.read_bytes() == ENTRY.read_bytes()
        shutil.rmtree(app)
        shutil.rmtree(private)
        empty = work / 'empty'
        empty.mkdir()
        env.update(PATH=str(empty), PYTHONHOME=str(work / 'missing-home'), PYTHONPATH=str(work / 'missing-site'))
        for arm, exe in products.items():
            try:
                run(work, logs, env, oracle, arm, exe)
            except Exception:
                errors.append((arm, 'run', traceback.format_exc()[-4000:]))
        if errors:
            raise AssertionError(errors)
        print('仅自动环境：编译入口 JIT/单文件；Click 与标准库为 CPython。不是 --native。')


if __name__ == '__main__':
    main(*(Path(p).absolute() for p in sys.argv[1:]))
