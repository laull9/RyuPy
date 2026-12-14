"""Run-built ABI only: no script, fallback or provider module in tested process."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def check(root, evidence):
    home = Path(sys.base_prefix)
    lib = home / 'lib/libpython3.12.so.1.0'
    base = home / 'lib/python3.12'
    dotnet = Path(shutil.which('dotnet')).resolve()
    assert __debug__ and sys.version_info[:3] == (3, 12, 13)
    ref = Path(__file__).with_name('oracle.py')
    oracle = subprocess.run([sys.executable, '-IBS', ref], capture_output=True, check=True)
    assert oracle.stdout == b'foreign True True True\nforward 3 True\nlocal 13 11 2 True\n' and not oracle.stderr
    (evidence / 'cp.stdout').write_bytes(oracle.stdout)
    outcomes, failures = {}, []
    for arm in ('stock', 'candidate'):
        tree = root / arm
        lab = root / ('host-' + arm)
        lab.mkdir()
        dllroot = lab / 'bin/Release/net10.0'
        cp = tree / 'runtime/RyuPy.CPython'
        shim = lab / 'libryupy_cpython.so'
        subprocess.run(['sh', cp / 'native/build.sh', home, lab, '3.12'], check=True)
        refs = [cp / 'RyuPy.CPython.csproj', tree / 'runtime/RyuPy.Runtime/RyuPy.Runtime.csproj']
        (lab / 'Bridge.csproj').write_text(
            '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
            '<TargetFramework>net10.0</TargetFramework><Nullable>enable</Nullable>'
            '<ImplicitUsings>enable</ImplicitUsings></PropertyGroup><ItemGroup>' +
            ''.join('<ProjectReference Include="' + escape(str(p)) + '"/>' for p in refs) +
            '</ItemGroup></Project>')
        shutil.copyfile(Path(__file__).with_name('Probe.cs.in'), lab / 'Probe.cs')
        subprocess.run([dotnet, 'build', '-c', 'Release', '--nologo', '-v:q'], cwd=lab, check=True)
        dll = dllroot / 'Bridge.dll'
        runtime = dllroot / 'RyuPy.Runtime.dll'
        bridge = dllroot / 'RyuPy.CPython.dll'
        assert sha(runtime) == sha(tree / 'runtime/RyuPy.Runtime/bin/Release/net10.0/RyuPy.Runtime.dll')
        assert sha(bridge) == sha(cp / 'bin/Release/net10.0/RyuPy.CPython.dll')
        save(evidence / (arm + '-inputs.json'), {str(p): sha(p) for p in [
            dotnet, Path(sys.executable), lib, dll, runtime, bridge, shim, lab / 'Probe.cs', ref]})
        for variant in ('legacy','native'):
            for case in ('deny','boundary','local'):
                key = arm + '-' + variant + '-' + case
                dest = evidence / key
                dest.mkdir()
                cfg = dest / 'config.json'
                report = dest / 'host.json'
                save(cfg, dict(schema=2, python_version='3.12.13', development=True,
                               home=str(home), library=str(lib), shim=str(shim), modules=[],
                               search_paths=[str(base),str(base / 'lib-dynload')],
                               container_transfer='proxy', cil_import_policy=dict(schema=1,
                                   compiled_modules=['__main__'],
                                   builtin_interfaces=[] if case == 'deny' else ['builtins'])))
                env = dict(DOTNET_ROOT=str(dotnet.parent), PATH='/missing', PYTHONPATH='/missing',
                           HOME=str(lab), LC_ALL='C.UTF-8', RYUPY_CPYTHON_REPORT=str(report),
                           RYUPY_CPYTHON_EXECUTION_AUDIT='1', DOTNET_DbgEnableMiniDump='0')
                if variant == 'native':
                    env['RYUPY_CPYTHON_NATIVE_METHODS'] = '1'
                result = subprocess.run([dotnet,dll,cfg,case,arm], cwd=dest, env=env, capture_output=True, timeout=45)
                (dest / 'stdout').write_bytes(result.stdout)
                (dest / 'stderr').write_bytes(result.stderr)
                (dest / 'exit').write_text(str(result.returncode))
                want = {'deny': b'denied\n', 'boundary': b''.join(oracle.stdout.splitlines(True)[:2]),
                        'local': b'stock missing\n' if arm == 'stock' else oracle.stdout.splitlines(True)[2]}[case]
                print(key,result.returncode,result.stdout,result.stderr[-750:],flush=True)
                try:
                    assert (result.returncode,result.stdout,result.stderr) == (0,want,b''), 'process'
                    r = json.loads(report.read_bytes())
                    policy, audit = r['cil_import_policy'], r['execution_audit']
                    assert r['state'] == 'closed' and r['bridge_calls'] > 0
                    assert not any(r[k] for k in ('handles','managed_roots','pending_releases','active_leases'))
                    assert Path(r['python_library']).samefile(lib) and Path(r['shim_library']).samefile(shim)
                    assert policy['compiled_declarations'] == 1 and policy['compiled_registrations'] == 0
                    assert policy['builtin_acquisitions'] == int(case != 'deny')
                    assert policy['denials'] == int(case == 'deny') and not policy['reverse_load_requests']
                    assert audit['enabled'] and audit['finalized'] and audit['hook_installed']
                    assert audit['startup_frames'] > 0 and not audit['dropped_frames'] and not audit['coverage_failures']
                    frames = [f for f in audit['frames'] if f['phase'] != 'startup']
                    assert audit['shutdown_frames'] == 0
                    assert sum(f['calls'] for f in frames) == audit['runtime_frames']
                    if variant == 'native' or case != 'boundary':
                        assert not frames, 'unexpected interpreted runtime frames'
                    else:
                        # Compatibility wrapper is pre-existing; compare full records, not just counts.
                        assert frames and not any('oracle.py' in f['file'] for f in frames)
                        if arm == 'candidate':
                            assert frames == outcomes['stock-legacy-boundary']['observed_frames'], 'compatibility drift'
                    outcomes[key] = dict(calls=r['bridge_calls'], observed_frames=frames)
                except (AssertionError,KeyError,OSError,ValueError) as e:
                    failures.append([key,repr(e)])
                save(evidence / 'results.json',dict(checked=outcomes,failures=failures,
                    is_cli=False, promotion=False, frame_coverage='partial'))
    assert not failures, failures


if __name__ == '__main__':
    check(Path(sys.argv[1]), Path(sys.argv[2]))
