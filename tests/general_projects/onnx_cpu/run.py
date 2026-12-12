#!/usr/bin/env python3
"""Linux / Windows x64 与 macOS arm64：真实 CPU ORT 双输入推理，模型、原生映像来源与缺件差分。"""
import argparse
import json
import math
from pathlib import Path
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'cpython'))
from onefile_support import audit_onefile_output
from support import (ROOT, built_product, check_generated_entry, checked, environment,
                     execute, inspect_host_report, provider_data, rid)
sys.path.insert(0, str(ROOT / 'tests/aot'))
from manifest_verify import image_header
sys.path.insert(0, str(HERE.parent))
from matplotlib_agg.run import readonly
from onnx_cpu.diagnostics import inference_stderr

VERSION = '3.11.14'
SITE = Path('lib/python3.11/site-packages')
MODEL = 'model data.onnx'
HOOK = dict(name='coloredlogs', version='15.0.1', file='coloredlogs.pth',
            sha256='dda83a855986efa5cd87f0248b0199c0086eb0e8e7fece7d6741959c5ce39536')
PIN = '{name}=={version}:{file}:{sha256}'.format(**HOOK)
PYBIND = 'onnxruntime.capi.onnxruntime_pybind11_state'
EXTENSION = Path('onnxruntime/capi/onnxruntime_pybind11_state.cpython-311-x86_64-linux-gnu.so')
SHARED = Path('onnxruntime/capi/libonnxruntime_providers_shared.so')
if sys.platform == 'darwin':
    sys.path.insert(0, str(HERE))
    import macos_images
    EXTENSION, SHARED = macos_images.EXTENSION, macos_images.SHARED
PINS = dict(line.split('==') for line in (HERE / 'requirements.txt').read_text().splitlines())
# -S 保证解释器不处理任何 site 钩子。直接加入待测原版轮子目录而不用 site.addsitedir。
ORACLE = """
import json, platform, runpy, sys
from importlib.metadata import version
assert platform.python_version() == sys.argv.pop(1)
sys.path.insert(0, sys.argv.pop(1))
for name, wanted in json.loads(sys.argv.pop(1)).items():
    assert version(name) == wanted, name
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
assert 'coloredlogs' not in sys.modules and 'site' not in sys.modules
"""
if sys.platform == 'win32':
    sys.path.insert(0, str(HERE))
    import windows_images
    SITE, EXTENSION, SHARED = windows_images.SITE, windows_images.EXTENSION, windows_images.SHARED
    PINS.update(line.split('==') for line in (HERE / 'requirements-win.txt').read_text().splitlines())
    ORACLE += windows_images.PROBE


def build(cli, inputs, work, mode, env, *, compact=False, observe=None, balanced=False, detached=False):
    """默认拒绝可执行 .pth；仅加入经审计的一项排除，不能移除或修改原版 wheel 文件。"""
    output = work / ('build-' + mode)
    options = [] if mode == 'onefile' else ['--mode', mode]
    command = [cli, inputs / 'app.py', '--bundle-data', inputs / 'data.json', *options]
    if detached:
        assert mode == 'onefile' and observe and rid() == 'linux-x64'
        command.extend(['--onefile', '--onefile-symbols', 'detached'])
    if balanced:
        assert mode == 'onefile'
        command.extend(['--onefile-compression', 'balanced'])
    if compact:
        command.append('--compact-provider-report')
    env = dict(env, VIRTUAL_ENV=str(inputs / 'venv'))
    blocked = execute([*command, '-o', work / ('blocked-' + mode)], cwd=work, env=env)
    assert blocked.returncode and '依赖site启动钩子 coloredlogs.pth'.encode() in blocked.stderr, blocked.stderr
    if (work / ('blocked-' + mode)).exists():
        shutil.rmtree(work / ('blocked-' + mode))
    started = time.perf_counter_ns()
    built = checked(execute([*command, '--exclude-site-hook', PIN, '-o', output], cwd=work,
                            env=env, timeout=1200), mode)
    build_ns = time.perf_counter_ns() - started
    inner = output
    if detached:
        inner, = output.glob('.ryupy-symbols-*.build')
        assert inner.stat().st_mode & 0o777 == 0o700
    data = provider_data(inner, 'app', mode)
    raw_report = (data / 'cpython-provider.json').read_bytes()
    report = json.loads(raw_report)
    if compact:
        # 本夹具只含字符串、整数、布尔与 null；紧凑形态应可逐字重建。
        def encoded(value):
            return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()
        assert encoded(report) == raw_report
        stats = {'interface_catalog_field_bytes': len(encoded(report['interface_catalog']))}
    else:
        # 逐字计量原始缩进 JSON；不可据此推断单文件体积。
        headings = list(re.finditer(rb'^  "((?:[^"\\]|\\.)+)": ', raw_report, re.MULTILINE))
        assert [json.loads(b'"' + h[1] + b'"') for h in headings] == list(report)
        stats = {}
        for index, header in enumerate(headings):
            if header[1] == b'interface_catalog':
                end = headings[index + 1].start() if index + 1 < len(headings) else raw_report.rfind(b'\n}')
                tail = raw_report[header.end():end]
                stats['interface_catalog_field_bytes'] = len(tail.removesuffix(b',\n'))
        assert stats, 'missing interface catalog in packaged audit report'
    stats['provider_report_bytes'] = len(raw_report)
    print(mode, '紧凑' if compact else '完整排版', json.dumps(stats, sort_keys=True), flush=True)
    assert (report['rid'], report['python_version']) == (rid(), VERSION)
    assert report['execution'] == 'ryupy_compiled_entry' and not report['delegated_local_modules']
    assert report['entry_provider'] == 'ryupy_compiled_source'
    if sys.platform == 'win32':
        windows_images.audit_bundle(inputs, data, report, MODEL)
    else:
        assert report['bundle_data'] == ['ryupy_compiled/' + MODEL]
    assert (data / 'python/ryupy_compiled' / MODEL).read_bytes() == (inputs / MODEL).read_bytes()
    closure = report['dependency_collection']
    assert closure['excluded_site_hook'] == HOOK, closure
    owners = {row['name']: row for row in closure['distributions']}
    assert {name: row['version'] for name, row in owners.items()} == PINS
    assert all(row['licenses'] and row['source']['wheel_tags'] for row in owners.values())
    assert HOOK['file'] not in owners[HOOK['name']]['files'] and not list(data.rglob(HOOK['file']))
    for path in (EXTENSION, SHARED):
        assert path.as_posix() in owners['onnxruntime']['files']
        assert (data / 'python' / SITE / path).is_file()
    if sys.platform == 'darwin':
        macos_images.audit_wheel(data / 'python' / SITE, owners)
    moved = work / ('搬迁 产品 ' + mode)
    if mode == 'onefile':
        if detached:
            public = output / 'app.detached/onefile'
            exe = public / 'app'
            assert list(public.iterdir()) == [exe] and exe.is_file() and not exe.is_symlink()
        else:
            exe = audit_onefile_output(output, 'app')
        check_generated_entry(built.stderr, exe)
        moved.mkdir()
        shutil.copy2(exe, moved)
    else:
        product = built_product(built.stderr, output, 'app', mode)
        exe = product.entry
        shutil.copytree(product.root, moved, symlinks=True)
    image_header(moved / exe.name, rid())
    if observe is not None:
        observe(data, inner / 'app.dist', moved / exe.name, report, stats, build_ns)
    shutil.rmtree(output)
    return moved / exe.name


def launch(work, env, mode, tag):
    """每臂独立进程；同名坏模型置于 cwd，不能代替 __file__ 同目录下的图。"""
    cwd = work / (mode + '-' + tag)
    cwd.mkdir()
    (cwd / MODEL).write_bytes(b'not an ONNX model')
    temp = cwd / '解包 临时'
    temp.mkdir()
    env = dict(env, PATH=str(cwd / 'empty'), HOME=str(cwd), TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp))
    if mode != 'oracle':
        env.update(PYTHONPATH=str(cwd / 'no-site'), PYTHONHOME=str(cwd / 'no-home'),
                   RYUPY_CPYTHON_REPORT=str(cwd / 'host.json'))
        if sys.platform == 'win32':
            env['RYUPY_CPYTHON_WINDOWS_MODULES'] = windows_images.WATCH
            for name in windows_images.CRT:
                (cwd / name).write_bytes(b'not a PE image')
    return cwd, temp, env


def invoke(command, work, env, mode, tag, source, width=8):
    cwd, temp, env = launch(work, env, mode, tag)
    result = execute([*command, source, width], cwd=cwd, env=env)
    if mode == 'onefile':
        assert not any(temp.iterdir()), ('临时目录未清理', result.stderr, list(temp.iterdir()))
    return result, cwd, temp


def inference(command, work, env, mode, source, oracle=None):
    result, cwd, temp = invoke(command, work, env, mode, source, source)
    return validate_inference(result, cwd, temp, command, work, mode, source, oracle)


def validate_inference(result, cwd, temp, command, work, mode, source, oracle):
    checked(result, mode)
    unexpected, saw_drm_warning = inference_stderr(result.stderr, sys.platform)
    assert not unexpected, result.stderr
    if saw_drm_warning and source != 'first':
        print(mode, source, '已观测到固定硬件探测警告；仍须通过 CPU 与来源合同', flush=True)
    model, providers, scores, images = json.loads(result.stdout)
    assert providers == ['CPUExecutionProvider'] and len(scores) == 3
    # 三组分别改变 features 与 lengths，解析值及同次 oracle 逐一比较，不接受常量输出。
    expected = []
    for sign, length in [(1, 60), (-1, 60), (1, 30)]:
        mean = sign * 479 / 960
        expected.append([mean + length / 100, mean - length / 100])
    for i, row in enumerate(scores):
        assert len(row) == 2
        for j, (dtype, shape, values) in enumerate(row):
            assert dtype == 'float32' and shape == [1] and len(values) == 1, row
            value = values[0]
            assert isinstance(value, float) and math.isfinite(value)
            assert math.isclose(value, expected[i][j], rel_tol=1e-6, abs_tol=1e-6), row
            if oracle is not None:
                assert math.isclose(value, oracle[i][j][2][0], rel_tol=1e-6, abs_tol=1e-6), row
    if mode == 'oracle':
        root = work / '输入 数据'
        site = root / 'venv' / SITE
    else:
        base = temp if mode == 'onefile' else command[0].parent / 'internal'
        host = inspect_host_report(cwd / 'host.json', base)
        python = Path(host['shim_library']).resolve().parent / 'python'
        root, site = python / 'ryupy_compiled', python / SITE
        assert Path(host['module_paths'][PYBIND]).resolve() == site / EXTENSION
        assert 'coloredlogs' not in host['module_paths']
    assert Path(model) == root / MODEL and not model.isascii(), model
    if sys.platform == 'darwin':
        macos_images.verify(images, site, work, mode, source, None if mode == 'oracle' else host)
    elif sys.platform == 'win32':
        assert images == []
        windows_images.verify(cwd, site, work, mode, source, None if mode == 'oracle' else host)
    else:
        assert sorted(map(Path, images)) == sorted([site / EXTENSION, site / SHARED]), images
    return scores


def missing(command, work, env, mode, extension):
    """暂停的进程尚未导入轮子；只动当前测试私有目录下的文件，不篡改 OneFile 二进制。"""
    cwd, temp, env = launch(work, env, mode, 'no-extension' if extension else 'no-model')
    with subprocess.Popen([*command, 'pause', '8'], cwd=cwd, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        parked = cwd / 'parked'
        try:
            if sys.platform == 'win32':
                model = windows_images.handshake(process.stdout)
            else:
                assert select.select([process.stdout], [], [], 90)[0], '等待导入前握手超时'
                model = Path(process.stdout.readline().decode().strip())
            if mode == 'oracle':
                root = work / '输入 数据'
                site = root / 'venv' / SITE
                assert model == root / MODEL
            else:
                root = temp if mode == 'onefile' else command[0].parent / 'internal'
                python = model.parents[1]
                assert python.name == 'python' and model == python / 'ryupy_compiled' / MODEL
                assert python.is_relative_to(root)
                site = python / SITE
            target = site / EXTENSION if extension else model
            assert root.is_relative_to(work) and target.resolve(strict=True) == target and target.is_file()
            assert target.is_relative_to(root)
            target.rename(parked)
            out, err = process.communicate(b'\n', timeout=90)
            assert process.returncode == 1 and not out, (process.returncode, out, err)
            if extension:
                assert f"ModuleNotFoundError: No module named '{PYBIND}'".encode() in err, err
            else:
                assert b'NoSuchFile: [ONNXRuntimeError] : 3 : NO_SUCHFILE' in err, err
                assert str(model).encode() in err, err
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            if parked.exists() and mode != 'onefile':
                parked.rename(target)
    if mode == 'onefile':
        assert not any(temp.iterdir()), list(temp.iterdir())


def verify(command, work, env, mode, oracle=None):
    root = work / '输入 数据' if mode == 'oracle' else command[0].parent
    with readonly(root):
        scores = inference(command, work, env, mode, 'path', oracle)
        inference(command, work, env, mode, 'bytes', scores if oracle is None else oracle)
        result, _, _ = invoke(command, work, env, mode, 'wrong-width', 'path', 10)
        assert result.returncode == 1 and not result.stdout
        assert b'InvalidArgument: [ONNXRuntimeError] : 2 : INVALID_ARGUMENT' in result.stderr, result.stderr
        assert b'input: features' in result.stderr and b'index: 2 Got: 10 Expected: 8' in result.stderr
    for extension in (False, True):
        missing(command, work, env, mode, extension)
    print(mode, 'CPU 推理：路径与字节各三组双输出、映像来源、宽度及两项缺件反证通过', flush=True)
    return scores


def main():
    if not __debug__:
        raise SystemExit('验收依赖断言，禁止关闭断言')
    parser = argparse.ArgumentParser(description=__doc__)
    report = parser.add_mutually_exclusive_group()
    report.add_argument('--balanced-report', type=Path, help='Linux 正式 CLI 默认与 balanced 配对')
    report.add_argument('--brotli-report', type=Path, help='Linux 同一真实归档的四种 Brotli 压缩对照')
    report.add_argument('--stage-report', type=Path, help='Linux 新进程 OneFile 分项诊断，输出至仓库外')
    report.add_argument('--stream-report', type=Path, help='Linux 私有流对照；不测应用启动')
    report.add_argument('--detached-report', type=Path, help='Linux 独立符号套件生产入口对照')
    report.add_argument('--symbol-report', type=Path, help='Linux q6 私有 ELF 符号外置实验')
    report.add_argument('--prefetch-report', type=Path, help='Linux q6 临时外壳逐文件预读对照')
    report.add_argument('--header-report', type=Path, help='Linux 同载荷 OneFile 常宽节点头对照')
    report.add_argument('--pair-report', type=Path, help='完整双模式的同一 CLI 紧凑审计配对；输出仓库外统计')
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--generator', type=Path, required=True)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--oracle-only', action='store_true')
    choice.add_argument('--ryupy', type=Path)
    parser.add_argument('--mode', choices=['standalone', 'onefile'], action='append')
    args = parser.parse_args()
    assert rid() in ('linux-x64', 'osx-arm64', 'win-x64')
    python = args.python.absolute()
    source = python.parent.parent
    assert (source / 'pyvenv.cfg').is_file()
    if any(k.endswith('_report') and v for k, v in vars(args).items()) and (args.oracle_only or args.mode):
        parser.error('报告模式要求 --ryupy 且不筛选模式')
    env = {k: v for k, v in environment().items() if not k.startswith(('VIRTUAL_ENV', 'CONDA'))}
    env.update(OPENBLAS_NUM_THREADS='1', COLOREDLOGS_AUTO_INSTALL='1')
    with tempfile.TemporaryDirectory(prefix='ryupy-ort-') as directory:
        work = Path(directory).resolve()
        assert not work.is_relative_to(ROOT)
        inputs = work / '输入 数据'
        inputs.mkdir()
        shutil.copy2(HERE / 'app.py', inputs)
        checked(execute([args.generator.absolute(), '-IB', HERE / 'generate.py', inputs / MODEL],
                        cwd=work, env=env), '独立环境生成并检查图')
        declaration = {'schema_version': 1, 'files': [{'source': MODEL}]}
        venv = inputs / 'venv'
        shutil.copytree(source, venv, symlinks=True)
        if sys.platform == 'darwin':
            macos_images.audit_wheel(venv / SITE)
        private = venv / python.relative_to(source)
        command = [private, '-IBS', '-X', 'utf8', '-c', ORACLE, VERSION, venv / SITE,
                   json.dumps(PINS), inputs / 'app.py']
        oracle = verify(command, work, env, 'oracle')
        if args.oracle_only:
            return
        if sys.platform == 'win32':
            declaration['files'].extend(windows_images.prepare(inputs, env))
        (inputs / 'data.json').write_text(json.dumps(declaration), encoding='utf-8')
        if args.balanced_report:
            from onnx_cpu.balanced import run
            return run(sys.modules[__name__], args, inputs, work, env, oracle, command)
        if args.brotli_report:
            from onnx_cpu.brotli.trace import run
            return run(sys.modules[__name__], args, inputs, work, env, oracle, command)
        if args.stage_report:
            from onnx_cpu.stages.trace import run
            return run(sys.modules[__name__], args, inputs, work, env, oracle, command)
        if args.stream_report:
            from onnx_cpu.streams.experiment import run
            return run(sys.modules[__name__], args, inputs, work, env, oracle, command)
        if args.symbol_report or args.detached_report:
            from onnx_cpu.symbols.trace import run
            return run(sys.modules[__name__], args, inputs, work, env, oracle, command)
        if args.prefetch_report:
            from onnx_cpu.headers.trace import run
            from onnx_cpu.prefetch import experiment
            return run(sys.modules[__name__], args, inputs, work, env, oracle, command, variant=experiment)
        if args.header_report:
            from onnx_cpu.headers.trace import run
            return run(sys.modules[__name__], args, inputs, work, env, oracle, command)
        if args.pair_report:
            from onnx_cpu.report_pair import paired
            return paired(sys.modules[__name__], args, inputs, work, env, oracle, command)
        products = {mode: build(args.ryupy.absolute(), inputs, work, mode, env)
                    for mode in dict.fromkeys(args.mode or ['standalone', 'onefile'])}
        shutil.rmtree(inputs)
        for mode, executable in products.items():
            verify([executable], work, env, mode, oracle)


if __name__ == '__main__':
    main()
