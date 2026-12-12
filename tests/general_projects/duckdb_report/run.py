#!/usr/bin/env python3
"""DuckDB + Jinja2 真实轮子搬迁差分：CIL 业务模块、只读数据库、传递原生依赖。"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'cpython'))
from onefile_support import audit_onefile_output
from support import ROOT, built_product, check_generated_entry, checked, environment, execute, inspect_host_report, provider_data, rid

sys.path.insert(0, str(ROOT / 'tests/aot'))
from manifest_verify import image_header

if sys.platform == 'win32':
    sys.path.insert(0, str(HERE))
    import windows_modules

VERSION = '3.9.25'
PACKAGES = {'duckdb': '1.4.4', 'jinja2': '3.1.6', 'markupsafe': '3.0.3'}
OWNERS = {'duckdb': 'duckdb', '_duckdb': 'duckdb', 'jinja2': 'jinja2', 'markupsafe._speedups': 'markupsafe'}
SITE = Path('Lib/site-packages' if sys.platform == 'win32' else 'lib/python3.9/site-packages')

VC_FILES = ['vc-runtime/msvcp140.dll', 'vc-runtime/source.json']


def prepare_msvc(inputs, env):
    """只在 Windows 声明受控 CRT 输入；不改变应用源码或依赖发现。"""
    checked(execute(['pwsh', '-NoProfile', '-NonInteractive', '-File', HERE / 'prepare_msvc.ps1',
                     '-Inputs', inputs], cwd=inputs, env=env), 'VS 2022 x64 CRT')
    declaration = {'schema_version': 1, 'files': [{'source': name} for name in VC_FILES]}
    (inputs / 'vc-bundle.json').write_text(json.dumps(declaration), encoding='utf-8')


def check_msvc(inputs, data, report):
    """核对随包副本和实际注册目录，不能让机器已有 VC 运行库掩盖漏打包。"""
    config = json.loads((data / 'ryupy-cpython.json').read_text(encoding='utf-8'))
    expected = Path('python/ryupy_compiled/vc-runtime')
    assert expected in map(Path, config['native_search_paths']), config['native_search_paths']
    assert set(report['bundle_data']) == {'ryupy_compiled/' + name for name in VC_FILES}
    for name in VC_FILES:
        assert (data / 'python/ryupy_compiled' / name).read_bytes() == (inputs / name).read_bytes()
    print('VS 2022 CRT：', (inputs / VC_FILES[1]).read_text(encoding='utf-8'), flush=True)


# 数据库只在对照解释器中生成，产品不能依赖构建目录中的数据库或预先渲染的报表。
SEED = """
import duckdb, platform, sys
assert platform.python_version() == sys.argv[2]
db = duckdb.connect(sys.argv[1])
db.execute("CREATE TABLE sales (region VARCHAR, amount INTEGER)")
db.executemany("INSERT INTO sales VALUES (?, ?)", [
    ("武汉 <A>", 17), ("上海 & 深圳", 12), ("武汉 <A>", 25)])
db.execute("INSERT INTO sales SELECT '分部' || (i % 12), i % 101 FROM range(50000) t(i)")
db.close()
"""


def relocate(cli, inputs, work, env, mode):
    """只复制公开产品；在丢弃构建目录前核实入口执行域、依赖闭包及实际文件。"""
    output = work / ('build-' + mode)
    entry = inputs / 'app.py'
    options = [] if mode == 'onefile' else ['--mode', mode]
    if sys.platform == 'win32':
        options.extend(['--bundle-data', inputs / 'vc-bundle.json'])
    built = checked(execute([cli, entry, *options, '-o', output], cwd=work,
                            env=dict(env, VIRTUAL_ENV=str(inputs / 'venv')), timeout=900), mode)
    data = provider_data(output, entry.stem, mode)
    report = json.loads((data / 'cpython-provider.json').read_text(encoding='utf-8'))
    assert report['rid'] == rid(), report['rid']
    assert report['python_version'] == VERSION
    assert report['execution'] == 'ryupy_compiled_entry' and not report['delegated_local_modules']
    if sys.platform == 'win32':
        check_msvc(inputs, data, report)
    selected = report['dependency_collection']['distributions']
    assert {row['name']: row['version'] for row in selected} == PACKAGES
    assert all(row['licenses'] and row['source']['wheel_tags'] for row in selected)
    inventory = {row['name']: set(row['files']) for row in selected}
    moved = work / ('搬迁 空格 ' + mode)
    if mode == 'onefile':
        executable = audit_onefile_output(output, entry.stem)
        check_generated_entry(built.stderr, executable)
        moved.mkdir()
        shutil.copy2(executable, moved)
    else:
        product = built_product(built.stderr, output, entry.stem, mode)
        executable = product.entry
        shutil.copytree(product.root, moved, symlinks=True)
    # 直接核验将搬迁的入口映像，防止仅凭宿主或 provider 声明推断目标架构。
    image_header(moved / executable.name, rid())
    shutil.rmtree(output)
    return moved / executable.name, inventory


def validate(mode, executable, inventory, work, env, expected, db, before):
    """独立 cwd 运行；目录产品再移走真实扩展，必须由该模块的缺失导致失败。"""
    cwd = work / ('run-' + mode)
    cwd.mkdir()
    temp = work / ('tmp-' + mode)
    temp.mkdir()
    run_env = dict(env, TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp))
    if sys.platform == 'win32':
        run_env['RYUPY_CPYTHON_WINDOWS_MODULES'] = windows_modules.WATCH
        # 仅为不可执行的文本；若误搜索当前目录，不能悄悄通过此正例。
        (cwd / windows_modules.CRT).write_text('not a PE image', encoding='ascii')
    log = cwd / 'host.json'
    actual = checked(execute([executable, db], cwd=cwd,
                             env=dict(run_env, RYUPY_CPYTHON_REPORT=str(log))), mode)
    assert actual.stdout == expected.stdout, actual.stdout
    assert actual.stderr == expected.stderr, actual.stderr
    assert (cwd / 'report.html').read_bytes() == (work / 'oracle/report.html').read_bytes()
    assert db.read_bytes() == before
    # 先核实实际加载的 libpython、shim、全部模块来源和宿主关闭，再检查轮子归属。
    root = temp if mode == 'onefile' else executable.parent / 'internal'
    report = inspect_host_report(log, root)
    site = Path(report['shim_library']).resolve().parent / 'python' / SITE
    for name, owner in OWNERS.items():
        module = Path(report['module_paths'][name]).resolve().relative_to(site)
        assert module.as_posix() in inventory[owner], (name, module, owner)
        if name in ('_duckdb', 'markupsafe._speedups'):
            assert module.suffix in ('.pyd', '.so'), module
    if sys.platform == 'win32':
        windows_modules.verify_packaged(report, mode)
        if mode != 'onefile':
            windows_modules.without_crt(mode, executable, work, run_env, db, before, expected)
    if mode == 'onefile':
        assert not any(temp.iterdir()), list(temp.iterdir())
    else:
        missing = work / ('missing-' + mode)
        missing.mkdir()
        extension = Path(report['module_paths']['_duckdb'])
        extension.rename(work / ('parked-' + mode))
        failed = execute([executable, db], cwd=missing, env=run_env)
        assert failed.returncode and b"ModuleNotFoundError: No module named '_duckdb'" in failed.stderr, failed.stderr
        assert not (missing / 'report.html').exists() and db.read_bytes() == before
    print(mode, 'CIL 入口 + CPython 依赖：搬迁、模块来源、只读 SQL 与 HTML 差分通过', flush=True)


def main():
    if not __debug__:
        raise SystemExit('验收依赖断言，禁止关闭断言')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ryupy', type=Path, required=True)
    parser.add_argument('--python', type=Path, required=True, help='装好固定依赖的私有 venv 解释器')
    parser.add_argument('--mode', choices=['jit', 'standalone', 'onefile'], action='append')
    parser.add_argument('--expected-rid', choices=['linux-x64', 'win-x64', 'osx-arm64'])
    args = parser.parse_args()
    if args.expected_rid:
        assert rid() == args.expected_rid, (rid(), args.expected_rid)
        image_header(args.ryupy, args.expected_rid)
        print('目标平台、CLI 映像：', rid(), flush=True)
    modes = args.mode or ['jit', 'standalone', 'onefile']
    env = {k: v for k, v in environment().items() if not k.startswith(('VIRTUAL_ENV', 'CONDA'))}
    python = args.python.absolute()
    source = python.parent.parent
    assert (source / 'pyvenv.cfg').is_file(), source
    with tempfile.TemporaryDirectory(prefix='ryupy-duck-report-') as directory:
        work = Path(directory).resolve()
        assert not work.is_relative_to(ROOT)
        inputs = work / 'inputs'
        inputs.mkdir()
        for name in ('app.py', 'report.py'):
            shutil.copy2(HERE / name, inputs / name)
        venv = inputs / 'venv'
        shutil.copytree(source, venv, symlinks=True)
        private = venv / python.relative_to(source)
        oracle = work / 'oracle'
        oracle.mkdir()
        db = work / '只读 数据.duckdb'
        checked(execute([private, '-I', '-B', '-c', SEED, db, VERSION], cwd=oracle, env=env), '建库')
        before = db.read_bytes()
        expected = checked(execute([private, '-B', inputs / 'app.py', db], cwd=oracle, env=env), '对照')
        assert db.read_bytes() == before
        html = (oracle / 'report.html').read_text(encoding='utf-8')
        assert html.count('<tr>') == 14 and '&amp;' in html and '&lt;A&gt;' in html, html
        if sys.platform == 'win32':
            prepare_msvc(inputs, env)
        products = {mode: relocate(args.ryupy.absolute(), inputs, work, env, mode)
                    for mode in dict.fromkeys(modes)}
        shutil.rmtree(inputs)
        empty = work / 'empty-path'
        empty.mkdir()
        polluted = dict(env, PATH=str(empty), PYTHONHOME=str(work / 'no-python'),
                        PYTHONPATH=str(work / 'no-site'))
        for mode, (executable, inventory) in products.items():
            validate(mode, executable, inventory, work, polluted, expected, db, before)


if __name__ == '__main__':
    main()
