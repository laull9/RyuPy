#!/usr/bin/env python3
"""通用权威模块命名空间产品门：多模块CIL、即时CP差分、JIT/AOT搬迁与来源/生命周期审计。"""
import argparse
import hashlib
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from compiled_source_contract import bait_control, check_payload
from ledger_audit_rows import display_origin, summarize_rows
from support import (
    ROOT, audit_native_paths, built_product, environment, generated_entry,
    inspect_host_report, provider_data, rid, standalone_layout,
)

CASES = ('eager', 'annotations', 'harbor_pair', 'frost_pair', 'generators', 'courier_hooks', 'marsh_hooks', 'sunrise_context', 'quartz_context', 'inlet_handlers', 'quarry_handlers', 'synchronized_maps', 'deferred_callbacks')
FEATURE_CASES = ('asyncio_tasks', 'cil_import_plan')


def audit_sources(report_path, count, version):
    report = json.loads(report_path.read_text())
    assert report['python_version'] == version
    assert report['execution'] == 'ryupy_compiled_entry'
    assert report['entry_provider'] == 'ryupy_compiled_source'
    assert not report['delegated_local_modules']
    plan = report['dependency_collection']['module_namespaces']
    assert plan['profile'] == 'experimental-stock-module-namespaces'
    rows = plan['modules']
    assert len(rows) == count
    assert all(row['compiled'] and row['execution'] == 'InstanceGlobals'
               and row['provider_namespace'] and row['reason'] == plan['profile'] for row in rows), rows
    return {'modules': rows, 'compiled_count': len(rows), 'delegated_count': 0}


def check_import_policy(observed, inputs, version):
    policy = observed['cil_import_policy']
    assert policy['compiled_declarations'] == policy['compiled_registrations'] == 3, policy
    assert policy['import_name_checks'] == 3, policy
    assert policy['builtin_acquisitions'] >= 1 and not policy['denials'], policy
    assert not policy['runtime_complete'] and not policy['startup_covered'] and not policy['python_cache_hits_covered']
    if version == '3.12.13':
        audit = observed['execution_audit']
        assert audit['hook_installed'] and audit['finalized']
        assert audit['dropped_frames'] == audit['coverage_failures'] == 0
        assert not audit['complete'] and not audit['startup_complete']
        # 只作此样本的反例探针；不能据路径授予权限或推断所有代码的执行归属。
        files = {str(inputs / rel) for rel in ('entry.py', 'external/ledger/__init__.py', 'external/ledger/rollup.py')}
        assert not any(row['origin'] == 'python' and row['file'] in files for row in audit['frames'])
        # 同一程序的虚拟文件名可随搬迁改变；固定样本运行期若新增普通解释帧，先阻断再复核。
        unexpected = [(row['qualname'], row['first_line']) for row in audit['frames']
                      if row['phase'] == 'runtime' and row['origin'] == 'python'
                      and row['file'] != '<frozen importlib._bootstrap>']
        assert not unexpected, unexpected


def check_missing_owner(config, run, label, executable, work, env):
    rejected_cases = {}
    original = config.read_bytes()
    try:
        for field, name in (('builtin_interfaces', 'sys'), ('compiled_modules', 'ledger.rollup')):
            modified = json.loads(original)
            modified['cil_import_policy'][field].remove(name)
            config.write_text(json.dumps(modified), encoding='utf-8')
            separate = dict(env, RYUPY_CPYTHON_REPORT=str(work / (name + '-rejected.json')))
            failed = run(label + '-removed-' + name, [executable], work, separate, check=False)
            assert failed.returncode and not failed.stdout, name
            assert b'cil_import_policy' in failed.stderr and name.encode() in failed.stderr, failed.stderr
            rejected = inspect_host_report(Path(separate['RYUPY_CPYTHON_REPORT']), executable.parent)
            assert rejected['cil_import_policy']['denials'] == 1, name
            rejected_cases[name] = {'exit': failed.returncode, 'state': rejected['state'],
                                    'denials': rejected['cil_import_policy']['denials']}
    finally:
        config.write_bytes(original)
    return rejected_cases


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save_evidence(directory, label, proof, host, report, oracle, actual, rejected, *, audit_rows=False):
    # 只保留固定样本的聚合观测，不上传本机路径、参数、原始逐帧行或可执行文件。
    audit = host['execution_audit']
    raw = report.read_bytes()
    if audit_rows:
        if json.loads(raw) != host:
            raise ValueError('ledger audit report changed')
        proof['audit_row_summary'] = summarize_rows(host)
    origins = {}
    for row in audit['frames']:
        phase = origins.setdefault(row['phase'], {})
        origin = display_origin(row['origin'])
        phase[origin] = phase.get(origin, 0) + row['calls']
    proof.update(label=label, state=host['state'], policy=host['cil_import_policy'],
                 audit={k: audit[k] for k in ('complete', 'startup_complete', 'hook_installed', 'finalized',
                                              'dropped_frames', 'coverage_failures')},
                 calls_by_origin=origins, rejected=rejected, host_sha256=hashlib.sha256(raw).hexdigest())
    for key, run in (('oracle', oracle), ('relocated', actual)):
        proof[key] = {'exit': run.returncode, 'stdout_sha256': hashlib.sha256(run.stdout).hexdigest(),
                      'stderr_sha256': hashlib.sha256(run.stderr).hexdigest()}
    directory.mkdir(parents=True, exist_ok=True)
    record = directory / (label + '.json')
    record.write_text(json.dumps(proof, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    record.with_suffix('.sha256').write_text(f'{digest(record)}  {record.name}\n', encoding='ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path, default=ROOT / 'target/debug/ryupy')
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--case', choices=CASES + FEATURE_CASES, action='append',
                        help='asyncio_tasks 需要 native-coroutines 构建的 CLI')
    parser.add_argument('--mode', choices=('jit', 'standalone', 'onefile', 'all'), default='all',
                        help='all 保持 JIT/目录 AOT 双形态；OneFile 可单独指定')
    parser.add_argument('--evidence-dir', type=Path, help='仅固定 3.12.13 导入门：逐形态输出无本机路径的摘要')
    parser.add_argument('--omit-compiled-sources', action='store_true', help='固定静态导入门：仅保留已编译模块的位置元数据')
    parser.add_argument('--audit-row-summary', action='store_true', help='附加固定 ledger 逐函数脱敏观测，不能授予执行资格')
    args = parser.parse_args()
    if args.audit_row_summary and (not args.evidence_dir or args.case != ['cil_import_plan']):
        parser.error('--audit-row-summary 需要 --evidence-dir 和单独 --case cil_import_plan')
    if args.omit_compiled_sources and args.case != ['cil_import_plan']:
        parser.error('--omit-compiled-sources 仅适用 --case cil_import_plan')
    args.cli, args.python = args.cli.resolve(), args.python.resolve()
    logs = Path.home() / '.cache/ryupy/validation/stock-module-namespaces'
    logs.mkdir(parents=True, exist_ok=True)
    logfile = logs / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ') + '.json')
    result = {'status': 'failed', 'steps': [], 'products': []}
    env = environment()
    dotnet = shutil.which('dotnet')
    assert dotnet
    print(logfile, flush=True)
    with tempfile.TemporaryDirectory(prefix='ryupy-module-namespaces-') as temporary:
        root = Path(temporary).resolve()
        def run(label, command, cwd, process_env=env, timeout=180, check=True):
            process = subprocess.run(list(map(str, command)), cwd=cwd, env=process_env,
                                     capture_output=True, timeout=timeout)
            row = {'label': label, 'argv': list(map(str, command)), 'exit': process.returncode,
                   'stdout': process.stdout.decode(errors='backslashreplace'),
                   'stderr': process.stderr.decode(errors='backslashreplace')}
            result['steps'].append(row)
            logfile.write_text(json.dumps(result, ensure_ascii=True, indent=2))
            print(label, process.returncode, flush=True)
            if check: assert process.returncode == 0, row
            return process
        try:
            version = run('fixed-cpython', [args.python, '-I', '-c', 'import platform; print(platform.python_version())'], root).stdout.decode().strip()
            result['python_version'] = version
            assert version in ('3.12.13', '3.13.3'), version
            if args.evidence_dir:
                assert args.case == ['cil_import_plan'] and version == '3.12.13'
            for case in args.case or CASES:
                fixture = ROOT / 'tests/cases/stock_module_namespaces' / case
                for mode in ('jit', 'standalone') if args.mode == 'all' else (args.mode,):
                    label = case + '-' + mode
                    if args.omit_compiled_sources:
                        label += '-metadata'
                    work = root / label
                    work.mkdir()
                    inputs, output = work / 'private input', work / 'build output'
                    shutil.copytree(fixture, inputs, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
                    run(label + '-venv', ['uv', 'venv', '--python', args.python, inputs / '.venv'], work)
                    oracle_env = env.copy()
                    strict = case == 'cil_import_plan'
                    if strict:
                        # 将构建时 venv 锁到本次 oracle 的同一基础解释器，拒绝 uv 静默换版。
                        identity = ('import sys,sysconfig; print(sys.implementation.name, '
                                    'sys.version_info[:3], sys.base_prefix, sysconfig.get_config_var("SOABI"))')
                        base = run(label + '-identity', [args.python, '-IB', '-c', identity], work)
                        executable = inputs / '.venv' / ('Scripts/python.exe' if rid().startswith('win-') else 'bin/python')
                        selected = run(label + '-selected', [executable, '-IB', '-c', identity], work)
                        assert base.stdout == selected.stdout and base.stdout.startswith(b'cpython '), label
                        oracle_env['PYTHONPATH'] = str(inputs / 'external')
                    oracle = run(label + '-cpython', [args.python, '-B', inputs / 'entry.py'], work, oracle_env)
                    command = [args.cli, '--cpython-provider', 'auto', '--experimental-stock-module-namespaces',
                               'build', inputs / 'entry.py', '-o', output]
                    if mode == 'standalone': command.append('--aot')
                    if mode == 'onefile': command.append('--onefile')
                    if strict:
                        command.extend(['--require-cil-import-plan', '-I', inputs / 'external'])
                    if args.omit_compiled_sources:
                        command.append('--omit-compiled-sources')
                    built = run(label + '-build', command, work, timeout=600)
                    if mode == 'onefile':
                        executable = generated_entry(built.stderr)
                        bundle, filename = executable.parent, executable.name
                        assert bundle == output / 'entry.onefile' and list(bundle.iterdir()) == [executable]
                    elif mode == 'standalone':
                        layout = standalone_layout(built.stderr, output, 'entry', rid())
                        bundle, filename = layout.dist, layout.native.name
                    else:
                        layout = built_product(built.stderr, output, 'entry', 'jit')
                        bundle, filename = layout.root, layout.entry.name
                    payload = provider_data(output, 'entry', mode)
                    source_record = audit_sources(payload / 'cpython-provider.json',
                                                  len(list(fixture.rglob('*.py'))), version)
                    if strict:
                        data = json.loads((payload / 'cpython-provider.json').read_text())
                        plan = data['dependency_collection']['cil_import_plan']
                        assert plan['coverage'] == 'static_imports_only' and not plan['runtime_complete']
                        assert plan['dynamic_execution'] == 'unverified'
                        assert plan['builtin_imports'] == ['sys']
                        assert sorted(plan['source_modules']) == ['__main__', 'ledger', 'ledger.rollup']
                        assert not data['package_inventory'] and not data['dynamic_modules']
                        config = json.loads((payload / 'ryupy-cpython.json').read_text())
                        assert config['schema'] == 2 and 'entry_script' not in config
                        assert config['cil_import_policy'] == {
                            'schema': 1, 'compiled_modules': ['__main__', 'ledger', 'ledger.rollup'],
                            'builtin_interfaces': ['sys']}
                        sources = check_payload(payload, inputs, data, config, args.omit_compiled_sources)
                        if args.evidence_dir:
                            proof = {
                                'compiled_source_payload': sources,
                                'schema': 1, 'python_version': version, 'build': data['source']['build_id'],
                                'source': [dict(module=row['module'], compiled=row['compiled'], execution=row['execution'])
                                           for row in source_record['modules']], 'config_schema': config['schema'],
                                'declared': config['cil_import_policy'], 'inventory': plan,
                                'inputs_sha256': {f.relative_to(fixture).as_posix(): digest(inputs / f.relative_to(fixture))
                                                  for f in fixture.rglob('*.py')},
                                'executable_sha256': digest(bundle / filename),
                                'config_sha256': digest(payload / 'ryupy-cpython.json'),
                                'provider_sha256': digest(payload / 'cpython-provider.json'),
                            }
                    # OneFile 删除私有目录前审计载荷；运行时只允许从本臂独占的解包根加载。
                    if mode == 'onefile': audit_native_paths(payload)
                    moved = work / '已搬迁 产品'
                    shutil.move(bundle, moved)
                    shutil.rmtree(inputs)
                    if output.exists(): shutil.rmtree(output)
                    if mode != 'onefile': audit_native_paths(moved)
                    report = work / 'host.json'
                    process_env = environment()
                    process_env.update(PATH='', PYTHONHOME='/missing-home', PYTHONPATH='/missing-path',
                                       RYUPY_CPYTHON_REPORT=str(report))
                    if strict and version == '3.12.13':
                        process_env['RYUPY_CPYTHON_EXECUTION_AUDIT'] = '1'
                    runtime_root = moved
                    if mode == 'onefile':
                        runtime_root = work / 'private-extraction'
                        runtime_root.mkdir()
                        process_env.update(TMPDIR=str(runtime_root), TMP=str(runtime_root), TEMP=str(runtime_root))
                    actual = run(label + '-relocated', [moved / filename],
                                 work, process_env, check=False)
                    if report.exists():
                        observed = json.loads(report.read_text())
                        result['products'].append({'label': label, 'source': source_record, 'host': observed})
                    assert (actual.returncode, actual.stdout, actual.stderr) == (oracle.returncode, oracle.stdout, oracle.stderr), label
                    observed = inspect_host_report(report, runtime_root)
                    carriers = observed['call_carriers']
                    assert carriers['native_calls'] > 0, carriers
                    for key in ('native_live', 'managed_handles', 'code_origin_records', 'code_origin_active'):
                        assert carriers[key] == 0, (key, carriers)
                    if strict:
                        check_import_policy(observed, inputs, version)
                        rejected = None  # 不篡改单文件的内嵌配置。
                        if mode != 'onefile':
                            # 仅在一次性产品上破坏清单。独立进程冷启，不能靠上一轮缓存通过。
                            location = moved / payload.relative_to(bundle) / 'ryupy-cpython.json'
                            rejected = check_missing_owner(location, run, label, moved / filename, work, process_env)
                            bait = bait_control(location.parent, label, moved / filename, work, process_env, run,
                                                oracle, inspect_host_report,
                                                lambda host: check_import_policy(host, inputs, version))
                            if args.evidence_dir:
                                proof['compiled_source_bait'] = bait
                        if args.evidence_dir:
                            save_evidence(args.evidence_dir, label, proof, observed, report, oracle, actual,
                                          rejected, audit_rows=args.audit_row_summary)
                    print('PASS', version, case, mode, flush=True)
                    shutil.rmtree(moved)
            result['status'] = 'passed'
        finally:
            result['temporary_products_cleaned'] = True
            logfile.write_text(json.dumps(result, ensure_ascii=True, indent=2))
    print(logfile, flush=True)


if __name__ == '__main__':
    main()
