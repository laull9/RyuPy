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



def witness(r,arm,variant,case):
    # b0f94da's zero-runtime expectation was wrong: 49231559179 recorded
    # real call carrier frames. This exact diagnostic is NOT production policy.
    expected_calls, n = {'deny':(11,2), 'boundary':(117,33),
                         'local':(8,1) if arm == 'stock' else (59,15)}[case]
    audit, carrier = r['execution_audit'], r['call_carriers']
    assert r['bridge_calls'] == expected_calls and r['late_releases'] == 0
    assert audit['python_version'] == '3.12.13' and not audit['complete']
    assert not audit['startup_complete'] and audit['startup_frames'] > 0
    assert sum(f['calls'] for f in audit['frames'] if f['phase']=='startup') == audit['startup_frames']
    startup = [f for f in audit['frames'] if f['phase'] == 'startup']
    coordinate_sha = hashlib.sha256(json.dumps(startup,sort_keys=True).encode()).hexdigest()
    assert coordinate_sha == {
        'native':'2ec3a1cd30ddaa6a47656184ab8169e34b01ea3c83d2b32300e43e50a3c65f8c',
        'legacy':'8b7238434633806201fb6c195f1506182f7959f1fbe07892500be549bc060dc3'}[variant]
    assert set(r['module_paths']) == {'encodings','encodings.aliases','encodings.utf_8'}
    assert set(r['module_paths'].values()) == {f['file'] for f in startup if f['file'].startswith('/')}
    rows = [f for f in audit['frames'] if f['phase'] != 'startup']
    expected = [dict(phase='runtime', origin='call_carrier_glue', file='<external CPython call>',
                     function='<module>', qualname='<module>', first_line=1, calls=n)]
    if variant == 'legacy' and case == 'boundary':
        expected += [dict(phase='runtime', origin='python', file='<string>', function='_rp_wrap_method',
                          qualname='_rp_wrap_method', first_line=2, calls=1),
                     dict(phase='runtime', origin='python', file='<string>', function='_rp_method',
                          qualname='_rp_wrap_method.<locals>._rp_method', first_line=3, calls=3)]
    assert rows == expected and audit['runtime_frames'] == sum(f['calls'] for f in expected)
    assert audit['shutdown_frames'] == 0 and carrier['native_calls'] == n
    # Negative-only counter residue was present on both products, not a clean teardown claim.
    prior = int(case == 'deny')
    assert carrier['managed_handles'] == 0 and carrier['pre_shutdown_gc'] is True
    assert carrier['native_live'] == carrier['code_origin_records'] == carrier['code_origin_active'] == prior
    assert r['cil_import_policy'] == dict(schema=1,coverage='managed_import_and_native_finder_only',
        runtime_complete=False,startup_covered=False,python_cache_hits_covered=False,
        compiled_declarations=1,compiled_registrations=0,import_name_checks=0,
        builtin_acquisitions=1-prior,reverse_load_requests=0,denials=prior)
    return dict(calls=r['bridge_calls'], startup_sha256=coordinate_sha, observed_frames=rows, policy=r['cil_import_policy'],
                carrier=carrier, prior_deny_residue=bool(prior))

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
                    observed = witness(r,arm,variant,case)
                    if arm == 'candidate' and case in ('boundary','deny'):
                        assert observed == outcomes['stock-'+variant+'-'+case], 'scope or callback drift'
                    outcomes[key] = observed
                except (AssertionError,KeyError,OSError,ValueError) as e:
                    failures.append([key,repr(e)])
                save(evidence / 'results.json',dict(checked=outcomes,failures=failures,
                    is_cli=False, promotion=False, frame_coverage='partial'))
    assert not failures, failures


if __name__ == '__main__':
    check(Path(sys.argv[1]), Path(sys.argv[2]))
