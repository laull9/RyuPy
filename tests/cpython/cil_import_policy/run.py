"""Linux x64 显式导入归属门：产品桥、真实 C shim、编译委托和 finder；不声称全阶段覆盖。"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SOURCE = Path(__file__).resolve().parent
POLICY = dict(schema=1, compiled_modules=['__main__', 'ledger', 'ledger.rollup', 'reverse_leaf'],
              builtin_interfaces=['sys'])


def run(cmd, work, **kwargs):
    return subprocess.run(cmd, cwd=work, check=True, **kwargs)


def prepare(work, python):
    base = run([python, '-IB', '-c', 'import sys; assert sys.version_info[:3] == (3, 12, 13); print(sys.base_prefix)'],
               work, text=True, capture_output=True)
    home = Path(base.stdout.strip())
    lib = home / 'lib'
    output = work / 'output'
    output.mkdir()
    shutil.copy2(SOURCE / 'Program.cs.in', work / 'Program.cs')
    for name in ('RyuPy.Runtime', 'RyuPy.CPython'):
        dll = ROOT / 'runtime' / name / 'bin/Release/net10.0' / (name + '.dll')
        shutil.copy2(dll, work / dll.name)
    for name in ('RuntimeDependencies.props', 'ThirdPartyNotices.sqlite3.txt'):
        shutil.copy2(ROOT / 'runtime/RyuPy.Runtime' / name, work / name)
    (work / 'Runner.csproj').write_text('''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>
<OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><AssemblyName>RyuPy.CPython.Tests</AssemblyName>
<ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable><TreatWarningsAsErrors>true</TreatWarningsAsErrors>
</PropertyGroup><Import Project="RuntimeDependencies.props"/><ItemGroup>
<Reference Include="RyuPy.CPython"><HintPath>RyuPy.CPython.dll</HintPath></Reference>
<Reference Include="RyuPy.Runtime"><HintPath>RyuPy.Runtime.dll</HintPath></Reference>
</ItemGroup></Project>''')
    run(['dotnet', 'build', 'Runner.csproj', '-c', 'Release', '-o', output, '-v', 'quiet'], work)
    run(['sh', ROOT / 'runtime/RyuPy.CPython/native/build.sh', home, output, '3.12'], work)
    return dict(schema=1, python_version='3.12.13', development=True, home=str(home),
                library=str(lib / 'libpython3.12.so'), shim=str(output / 'libryupy_cpython.so'),
                search_paths=[str(lib / 'python3.12'), str(lib / 'python3.12/lib-dynload'), str(output)],
                modules=['sys', 'builtins', 'foreign', 'ledger', 'reverse_leaf'])


def invalid(work, config):
    checks = [None, {}, dict(POLICY, schema=2), dict(POLICY, fallback=True),
              dict(POLICY, builtin_interfaces=['sys', 'sys']), dict(POLICY, builtin_interfaces=['foreign']),
              dict(POLICY, compiled_modules=['ledger']), dict(POLICY, compiled_modules=['__main__', 'a.b']),
              dict(POLICY, compiled_modules=['__main__', 'sys.fake']),
              dict(POLICY, compiled_modules=['__main__', 'a..b'])]
    checks += [dict(POLICY, compiled_modules=['__main__', name]) for name in
               ('', 'A ', 'a.*', '5abc', '__main__', '包', 'sys', '__main__.child', 'a\x00b')]
    inputs = [json.dumps(dict(config, schema=2, cil_import_policy=p)) for p in checks]
    valid = json.dumps(dict(config, schema=2, cil_import_policy=POLICY))
    inputs += [json.dumps(dict(config, schema=2)), json.dumps(dict(config, cil_import_policy=POLICY)),
               valid[:-1] + ', "schema": 2}', valid[:-1] + ', "cil_import_policy": null}',
               valid[:-1] + ', "entry_script": "missing.py"}', valid[:-1] + ', "native_inspect_profile": true}']
    for n, content in enumerate(inputs):
        path = work / ('bad-%d.json' % n)
        path.write_text(content)
        yield path


def check_legacy(work, legacy, config, marker):
    # 配对旧桥的负例必须在加载 shim 和应用之前失败；若它静默退回兼容模式就会命中磁盘诱饵。
    old = work / 'old'
    old.mkdir()
    for file in (work / 'output').glob('RyuPy.CPython.Tests.*'):
        shutil.copy2(file, old / file.name)
    for name in ('RyuPy.CPython.dll', 'RyuPy.Runtime.dll'):
        shutil.copy2(legacy / name, old / name)
    path = work / 'v2.json'
    path.write_text(json.dumps(dict(config, schema=2, cil_import_policy=POLICY)))
    result = subprocess.run(['dotnet', old / 'RyuPy.CPython.Tests.dll', path, 'legacy'],
                            cwd=work, text=True, capture_output=True)
    assert result.returncode == 0 and result.stdout.strip() == 'PASS legacy rejected v2' and not result.stderr, result
    assert not marker.exists()
    print('PASS legacy rejected v2', flush=True)


def test(work, config, legacy=None):
    output = work / 'output'
    marker = work / 'executed'
    for name in ('foreign', 'unlisted'):
        (output / (name + '.py')).write_text(f"open({str(marker)!r}, 'a').write('{name}')\n")
    runner = ['dotnet', output / 'RyuPy.CPython.Tests.dll', work / 'config.json']
    run(runner + ['invalid', *invalid(work, config)], work)
    if legacy is not None:
        check_legacy(work, legacy, config, marker)
    for mode in ('policy', 'compat'):
        data = dict(config, schema=2, cil_import_policy=POLICY) if mode == 'policy' else config
        (work / 'config.json').write_text(json.dumps(data))
        report_path = work / (mode + '.json')
        env = dict(os.environ, RYUPY_CPYTHON_EXECUTION_AUDIT='1', RYUPY_CPYTHON_REPORT=str(report_path))
        run(runner + [mode], work, env=env)
        report = json.loads(report_path.read_bytes())
        audit = report['execution_audit']
        assert report['state'] == 'closed' and audit['hook_installed'] and audit['finalized']
        assert audit['dropped_frames'] == audit['coverage_failures'] == 0
        assert not audit['complete'] and not audit['startup_complete']
        if mode == 'policy':
            assert not marker.exists()
            policy = report['cil_import_policy']
            assert policy['compiled_registrations'] == 4 and policy['builtin_acquisitions'] >= 5
            assert policy['reverse_load_requests'] == 1 and policy['denials'] == 21
            assert policy['import_name_checks'] == 12
            assert not policy['runtime_complete'] and not policy['startup_covered'] and not policy['python_cache_hits_covered']
            assert not any(Path(row['file']).name in ('foreign.py', 'unlisted.py') for row in audit['frames'])
            print('PASS', policy, flush=True)
        else:
            assert 'cil_import_policy' not in report and marker.read_text() == 'foreign'
            assert any(row['file'] == str(output / 'foreign.py') for row in audit['frames'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--legacy', type=Path, help='旧版 Release 目录，需含旧 Runtime 与 CPython DLL')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='ryupy-cil-import-') as tmp:
        workspace = Path(tmp)
        test(workspace, prepare(workspace, args.python.resolve()), args.legacy)
