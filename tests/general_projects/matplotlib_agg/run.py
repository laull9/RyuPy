#!/usr/bin/env python3
"""Matplotlib 上游股票图：同版本 Agg 像素与资源来源、只读搬迁及独立缺件反证。"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
from agg_stderr import matching_stderr
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'cpython'))
from onefile_support import audit_onefile_output
from support import (ROOT, built_product, check_generated_entry, checked, environment,
                     execute, inspect_host_report, provider_data, rid)
sys.path.insert(0, str(ROOT / 'tests/aot'))
from manifest_verify import image_header

if sys.platform == 'win32':
    # 复用既有 VS 2022 签名校验、声明与清单门；不从 PATH 或系统目录复制 CRT。
    sys.path.insert(0, str(HERE.parent))
    from duckdb_report.run import check_msvc, prepare_msvc

# 只校验下载的外部可执行测试输入身份；不改变产品的普通文件清单策略。
GALLERY_SHA256 = '37d88e29b418ae2854d0682c0ab1e4297018cd0c8e35755b9d850e4211d07d63'
DATA = Path('matplotlib/mpl-data')
FONT = Path('fonts/ttf/DejaVuSans.ttf')
STYLE = Path('stylelib/ggplot.mplstyle')
CSV = Path('sample_data/Stocks.csv')
RC = Path('matplotlibrc')
# 版本和条件依赖按被测解释器的 marker 求值，不能假定驱动与应用使用同一 Python。
IDENTIFY = """
import json, platform, sys
from importlib.metadata import version
from packaging.requirements import Requirement
from pathlib import Path
from agg_stderr import matching_stderr
pins = {}
for line in Path(sys.argv[1]).read_text(encoding='utf-8').splitlines():
    req = Requirement(line)
    if not req.marker or req.marker.evaluate():
        actual = version(req.name)
        assert actual in req.specifier, (line, actual)
        pins[req.name] = actual
print(json.dumps([platform.python_version(), pins]))
"""
# 独立解释器解码，避免 PNG 编码器 metadata 变化影响像素判定。
DECODE = """
from PIL import Image
import sys
with Image.open('chart.png') as image:
    size = int(sys.argv[1])
    assert image.format == 'PNG' and image.size == (6 * size, 8 * size), image.size
    rgba = image.convert('RGBA')
    assert any(lo != hi for lo, hi in rgba.getextrema()[:3])
    sys.stdout.buffer.write(rgba.tobytes())
"""


@contextmanager
def windows_readonly(root):
    """Windows chmod 不能禁止目录中新建文件；只对私有副本临时拒绝当前 SID 写入。"""
    tools = Path(os.environ['SystemRoot']) / 'System32'
    identity = subprocess.check_output([tools / 'whoami.exe', '/user', '/fo', 'csv', '/nh'], timeout=30)
    sid = '*' + re.search(rb'S-1-\d+(?:-\d+)+', identity).group().decode('ascii')
    acl = [tools / 'icacls.exe', root]
    existing = next(p for p in root.rglob('*') if p.is_file() and p.resolve() == p)
    try:
        subprocess.run([*acl, '/deny', sid + ':(OI)(CI)(WD,AD)'], check=True, timeout=120)
        # 不能因 Windows runner 权限过高而把一次可写运行算成只读验收。
        for target, operation in ((root / 'must-not-create', 'xb'), (existing, 'ab')):
            try:
                with target.open(operation):
                    raise AssertionError(('Windows 仍可写入', target))
            except PermissionError:
                pass
        yield
    finally:
        subprocess.run([*acl, '/remove:d', sid], check=True, timeout=120)


@contextmanager
def readonly(root):
    """只改测试自己复制的目录，绝不跟随符号链接修改源 venv 或宿主解释器。"""
    if sys.platform == 'win32':
        with windows_readonly(root):
            yield
        return
    modes = {}
    try:
        for path in [root, *root.rglob('*')]:
            if not path.is_symlink():
                modes[path] = path.stat().st_mode & 0o777
                path.chmod(modes[path] & ~0o222)
        assert not os.access(root, os.W_OK), '需要普通用户执行才能验证只读目录'
        yield
    finally:
        for path, mode in modes.items():
            path.chmod(mode)


def build(cli, mode, work, inputs, env, version, site, pins):
    """用户入口：自动环境，单文件用默认模式，仅复制真正交付给用户的目录或入口。"""
    output = work / ('build-' + mode)
    options = [] if mode == 'onefile' else ['--mode', mode]
    if sys.platform == 'win32':
        options.extend(['--bundle-data', inputs / 'vc-bundle.json'])
    built = checked(execute([cli, inputs / 'app.py', *options, '-o', output], cwd=work,
                            env=dict(env, VIRTUAL_ENV=str(inputs / 'venv')), timeout=900), mode)
    data = provider_data(output, 'app', mode)
    report = json.loads((data / 'cpython-provider.json').read_text(encoding='utf-8'))
    assert (report['rid'], report['python_version']) == (rid(), version)
    assert report['execution'] == 'ryupy_compiled_entry' and not report['delegated_local_modules']
    owners = {r['name']: r for r in report['dependency_collection']['distributions']}
    if sys.platform == 'win32':
        check_msvc(inputs, data, report)
        config = json.loads((data / 'ryupy-cpython.json').read_text(encoding='utf-8'))
        # NumPy 自带独立 OpenBLAS；只有随包 DLL 登记在实际搜索路径中才算闭包。
        libs = Path('python') / site / 'numpy.libs'
        assert libs in map(Path, config['native_search_paths'])
        blas, = (data / libs).glob('libopenblas*.dll')
        assert blas.is_file() and 'numpy.libs/' + blas.name in owners['numpy']['files']
        assert not list(data.rglob('PSAPI.dll'))
    assert {name: row['version'] for name, row in owners.items()} == pins
    manual = '../' * len(site.parts) + 'share/man/man1/ttx.1'
    assert owners['fonttools']['manual_pages'] == [manual]
    assert manual not in owners['fonttools']['files'] and not list(data.rglob('ttx.1'))
    for resource in (RC, STYLE, FONT, CSV):
        assert (DATA / resource).as_posix() in owners['matplotlib']['files']
        assert (data / 'python' / site / DATA / resource).is_file()
    moved = work / ('搬迁 空格 ' + mode)
    if mode == 'onefile':
        executable = audit_onefile_output(output, 'app')
        check_generated_entry(built.stderr, executable)
        moved.mkdir()
        shutil.copy2(executable, moved)
    else:
        product = built_product(built.stderr, output, 'app', mode)
        executable = product.entry
        shutil.copytree(product.root, moved, symlinks=True)
    image_header(moved / executable.name, rid())
    shutil.rmtree(output)
    return moved / executable.name


def process(command, cwd, env, caller, product):
    """两种 cwd 分离，配置与字体缓存每次为空；只给调用方和解包区写权限。"""
    cwd.mkdir()
    if caller:
        (cwd / RC).write_text('figure.dpi: 80\n', encoding='ascii')
    temp = cwd / 'unpack'
    temp.mkdir()
    config = cwd / 'config'
    config.mkdir()
    overrides = dict(MPLBACKEND='Agg', MPLCONFIGDIR=str(config), TMPDIR=str(temp),
                     TEMP=str(temp), TMP=str(temp), HOME=str(cwd), PATH=str(cwd / 'no-bin'))
    if product:
        overrides.update(PYTHONHOME=str(cwd / 'no-home'), PYTHONPATH=str(cwd / 'no-site'),
                         RYUPY_CPYTHON_REPORT=str(cwd / 'host.json'))
    return execute(command, cwd=cwd, env=dict(env, **overrides))


def positive(command, cwd, env, caller, mode, site, python):
    result = checked(process(command, cwd, env, caller, mode != 'oracle'), mode)
    if mode != 'oracle':
        root = cwd / 'unpack' if mode == 'onefile' else command[0].parent / 'internal'
        host = inspect_host_report(cwd / 'host.json', root)
        site = Path(host['shim_library']).resolve().parent / 'python' / site
        for module in ('matplotlib.ft2font', 'matplotlib.backends._backend_agg',
                       'numpy.core._multiarray_umath', 'PIL._imaging'):
            path = Path(host['module_paths'][module]).resolve()
            assert path.is_relative_to(site) and path.suffix in ('.so', '.pyd'), path
        if mode == 'onefile':
            assert not any(root.iterdir()), '解包目录未清理'
    data = site / DATA
    summary, rc, loaded, sheet, font = result.stdout.decode('utf-8').splitlines()
    assert summary.lower() == 'agg 10 524', summary
    expected = [(cwd if caller else data) / RC, data, data / STYLE, data / FONT]
    assert [(cwd / item).resolve() for item in (rc, loaded, sheet, font)] == expected, result.stdout
    pixels = checked(execute([python, '-I', '-B', '-c', DECODE, 80 if caller else 100],
                             cwd=cwd, env=env), 'PNG 解码')
    return pixels.stdout, result.stderr


def negatives(command, work, env, site, mode):
    """只动私有副本；调用方 rc 存在时，仍不能替代发布物缺失的默认配置。"""
    for index, resource in enumerate((RC, STYLE, FONT, CSV)):
        target = site / DATA / resource
        parked = work / 'parked'
        # 反证操作只能移动私有副本内的常规文件，不允许通过父目录链接触及原安装。
        if not (target.is_relative_to(work) and target.resolve(strict=True) == target and target.is_file()):
            raise ValueError(f'禁止移动非私有常规资源：{target}')
        target.rename(parked)
        try:
            cwd = work / f'{mode}-missing-{index}'
            failure = process(command, cwd, env, True, mode != 'oracle')
            assert failure.returncode and resource.name.encode() in failure.stderr, failure.stderr
            assert not (cwd / 'chart.png').exists()
        finally:
            parked.rename(target)


def main():
    if not __debug__:
        raise SystemExit('验收依赖断言，禁止使用 -O、-OO 或 PYTHONOPTIMIZE')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--gallery', type=Path, required=True, help='上游 v3.9.4 stock_prices.py 原文件')
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--oracle-only', action='store_true')
    choice.add_argument('--ryupy', type=Path)
    parser.add_argument('--mode', choices=['jit', 'standalone', 'onefile'], action='append')
    args = parser.parse_args()
    # 向私有项目写入刚校验过的同一份字节，避免校验路径后再次读取可变输入。
    gallery = args.gallery.read_bytes()
    if hashlib.sha256(gallery).hexdigest() != GALLERY_SHA256:
        parser.error('--gallery 必须是 Matplotlib v3.9.4 上游原版 stock_prices.py，SHA256 不符')
    python = args.python.absolute()
    source = python.parent.parent
    assert (source / 'pyvenv.cfg').is_file()
    if sys.platform == 'win32':
        assert rid() == 'win-x64', rid()
        if args.ryupy:
            image_header(args.ryupy, rid())
    env = {k: v for k, v in environment().items()
           if not k.startswith(('MPL', 'VIRTUAL_ENV', 'CONDA', 'MATPLOTLIB', 'DISPLAY'))}
    env.update(OPENBLAS_NUM_THREADS='1')
    with tempfile.TemporaryDirectory(prefix='ryupy-mpl-') as temporary:
        work = Path(temporary).resolve()
        assert not work.is_relative_to(ROOT)
        inputs = work / 'inputs'
        inputs.mkdir()
        shutil.copy2(HERE / 'app.py', inputs)
        (inputs / 'stock_prices.py').write_bytes(gallery)
        venv = inputs / 'venv'
        shutil.copytree(source, venv, symlinks=True)
        private = venv / python.relative_to(source)
        identify = checked(execute([private, '-I', '-B', '-c', IDENTIFY, HERE / 'requirements.txt'],
                                   cwd=work, env=env), '固定解释器和轮子版本')
        version, pins = json.loads(identify.stdout)
        assert version in ('3.9.25', '3.12.13'), version
        if sys.platform == 'win32':
            assert version == '3.12.13'
            site = Path('Lib/site-packages')
        else:
            site = Path('lib/python' + version.rsplit('.', 1)[0] + '/site-packages')
        assert (venv / site).resolve() == venv / site
        command = [private, '-B', '-X', 'utf8', inputs / 'app.py']
        with readonly(venv / site):
            oracle = [positive(command, work / f'oracle-{caller}', env, caller, 'oracle', venv / site, python)
                      for caller in (False, True)]
        negatives(command, work, env, venv / site, 'oracle')
        print(version, 'CPython：上游 10 条时序，默认/调用方 rc 与四种缺资源反证通过', flush=True)
        if args.oracle_only:
            return
        if sys.platform == 'win32':
            prepare_msvc(inputs, env)
        products = {mode: build(args.ryupy.absolute(), mode, work, inputs, env, version, site, pins)
                    for mode in dict.fromkeys(args.mode or ['standalone', 'onefile'])}
        shutil.rmtree(inputs)
        for mode, executable in products.items():
            with readonly(executable.parent):
                for caller in (False, True):
                    actual = positive([executable], work / f'{mode}-{caller}', env, caller, mode, site, python)
                    assert actual[0] == oracle[caller][0], (mode, caller, 'RGBA 像素不同')
                    assert matching_stderr(actual[1], oracle[caller][1], inputs / 'stock_prices.py',
                                           windows=os.name == 'nt', macos=sys.platform == 'darwin'), (
                                               mode, caller, actual[1], oracle[caller][1])
            if mode != 'onefile':
                negatives([executable], work, env, executable.parent / 'internal/python' / site, mode)
            print(version, mode, '只读搬迁、真实来源与 RGBA 像素差分通过', flush=True)


if __name__ == '__main__':
    main()
