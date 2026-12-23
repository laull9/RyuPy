"""在真实 TraceAdapterHost 中复检六个传播位置与四个拒绝；期望由本轮 CP 生成。"""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / 'tests'))
from benchlib.artifact import verified_managed
FIXTURES = ROOT / 'tests/fixtures/trace_adapter_s2'
TEMP = Path(os.environ['RUNNER_TEMP'])
LOG = TEMP / 'logs'
CASES = ('explicit_inner', 'explicit_module', 'recursive', 'reused', 'native_local', 'native_outer')


def run(label, argv, *, env=None, reject=False, timeout=240):
    print(label, *argv, flush=True)
    result = subprocess.run(argv, env=env, capture_output=True, timeout=timeout)
    (LOG / (label + '.stdout')).write_bytes(result.stdout)
    (LOG / (label + '.stderr')).write_bytes(result.stderr)
    (LOG / (label + '.exit')).write_text(str(result.returncode))
    if reject:
        if result.returncode != 1 or b'E0305' not in result.stderr or b'S2a probe' not in result.stderr:
            raise RuntimeError((label, result.returncode, result.stderr[-1500:]))
    elif result.returncode:
        raise RuntimeError((label, result.returncode, result.stdout[-1500:], result.stderr[-1500:]))
    return result


def freeze():
    assert sys.implementation.name == 'cpython' and sys.version_info[:3] == (3, 12, 13)
    inspect = runpy.run_path(str(FIXTURES / 'observer.py'))['inspect']
    expected = {}
    for name in CASES:
        result = inspect(runpy.run_path(str(FIXTURES / (name + '.py')))['result'])
        if not result['frames'] or any(frame['line'] < 1 for frame in result['frames']):
            raise RuntimeError(('缺真实 CP 帧', name))
        expected[name] = result
        print(name, result)
    (LOG / 'live-cp.json').write_text(json.dumps(expected, ensure_ascii=False, indent=2))
    return expected


def unique(root, name):
    found, = root.rglob(name)
    print(found, hashlib.sha256(found.read_bytes()).hexdigest())
    return found


def tools(probe):
    kind = 'probe' if probe else 'default'
    artifacts = TEMP / ('dotnet-' + kind)
    run(kind + '-runtime', ['dotnet', 'build', 'runtime/RyuPy.CPython', '-c', 'Release',
                           '--artifacts-path', artifacts, '-p:TraceAdapterTest=' + str(probe).lower()], timeout=600)
    dll = unique(artifacts / 'bin/RyuPy.CPython', 'RyuPy.Runtime.dll')
    cargo = TEMP / ('cargo-' + kind)
    env = dict(os.environ, CARGO_TARGET_DIR=str(cargo), RYUPY_RUNTIME_DIR=str(dll.parent))
    features = ['--features', 'trace-adapter-test'] if probe else []
    run(kind + '-compiler', ['cargo', 'build', '--locked', '-p', 'ryupy-cli', *features],
        env=env, timeout=1400)
    cli = cargo / 'debug/ryupy'
    print(cli, hashlib.sha256(cli.read_bytes()).hexdigest())
    return cli, dll, env


def generate(tool, name, kind, reject=False):
    cli, _, env = tool
    out = TEMP / kind / name
    source = FIXTURES / (name + '.py')
    if out.exists() or out.is_symlink():
        raise RuntimeError(('非独占生成目录', out))
    run(kind + '-' + name, [cli, '--native', 'build', source, '--out-dir', out], env=env, reject=reject)
    if reject:
        if out.is_symlink() or any(p.is_symlink() or p.suffix == '.dll' for p in out.rglob('*')):
            raise RuntimeError('拒绝后仍有生成程序集或链接')
        return None
    # 公开根是 apphost，CIL 只取本次发布的规范 internal 目录；不允许退回旧式平铺布局。
    dll = verified_managed(out, name)
    if dll != out / 'internal' / (name + '.dll'):
        raise RuntimeError(('生成程序集不在规范目录', dll))
    print(dll, hashlib.sha256(dll.read_bytes()).hexdigest())
    return dll


def main():
    expected = freeze()
    if sys.argv[1:] == ['oracle']:
        return
    run('native-adapter', ['dotnet', 'test', 'runtime/RyuPy.Runtime.Tests', '-c', 'Release',
        '--artifacts-path', TEMP / 'native-adapter-tests', '-p:TraceAdapterTest=true',
        '--filter', 'FullyQualifiedName~PyTraceNativeAdapterTests',
        '--logger', 'trx;LogFileName=adapter.trx', '--results-directory', LOG], timeout=600)
    rows = ET.parse(LOG / 'adapter.trx').findall('.//{*}UnitTestResult')
    if len(rows) != 5 or any(row.attrib['outcome'] != 'Passed' for row in rows):
        raise RuntimeError('原生适配器负例未精确 5/5')
    normal = tools(False)
    probe = tools(True)
    with_feature = probe[2]
    test = run('real-driver', ['cargo', 'test', '--locked', '-p', 'ryupy-driver',
               '--features', 'trace-adapter-test', '--test', 'trace_adapter_s2', '--', '--nocapture'],
               env=with_feature, timeout=720)
    if b'1 passed; 0 failed' not in test.stdout:
        raise RuntimeError('缺真实 driver 阶段测试')
    default_pe = generate(normal, 'explicit_inner', 'control')
    for name in ('bare_reject', 'cause_reject', 'generator_reject', 'nested_handler_reject'):
        generate(probe, name, 'reject', reject=True)
    generated = {name: generate(probe, name, 'generated') for name in CASES}
    for name, pe in generated.items():
        artifacts = TEMP / 'hosts' / name
        run(name + '-host', ['dotnet', 'build', 'tests/trace_adapter_s2_host/TraceAdapterHost.csproj',
            '-c', 'Release', '--artifacts-path', artifacts,
            '-p:ProbeRuntime=' + str(probe[1]), '-p:ProbeGenerated=' + str(pe)], env=with_feature)
        host = unique(artifacts / 'bin/TraceAdapterHost', 'TraceAdapterHost.dll')
        evidence = LOG / name
        result = run(name + '-real', ['dotnet', host, name, evidence, probe[1], pe, normal[1], default_pe],
                     env=with_feature, timeout=60)
        actual = json.loads((evidence / 'actual.json').read_bytes())
        if result.stderr or actual != expected[name]:
            raise RuntimeError((name, actual, expected[name], result.stderr))
        print('真实 PE、顺序、历史和帧行号一致', name)


if __name__ == '__main__':
    main()
