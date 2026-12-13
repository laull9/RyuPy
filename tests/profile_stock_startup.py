"""不改三入口，普通 Release CLI 默认与显式去 DWARF。官方计时、诊断壳和观察彻底分开。"""
import hashlib
import itertools
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

from profile_local_reductions import (CASES, CHILD, PYTHON, ROOT, candidate_identity, linked_files, observe,
                                      package, prepare, require, runtime, sample, sha256, source, write_json)
from general_projects.onnx_cpu.stages.pack import republish
from manifest_verify import no_duplicate_keys
from profile_text_coordinates import DRIFT_LIMIT, summarize
from stock_startup_inventory import compare, measure


# 9ecf051、49095718295 的同轮 CP 输出；只锁业务，不继承彼时产物时钟。
ORACLE = {
    'original': 'd2bbf0b9815be5ff97406b3214803091c5afff7ff5de9f4cde4cf8065da8b8f5',
    'alias': '4587e3687289948acc693b65cd1e053384b16efadda02183438cd8da9b3594a2',
    'controls': '4de8520b750a5cd1a5f8f2aa8d2222aaec53794201d9fe471a43ce391d1e9eac',
}


def stages(raw, before, after, elapsed, archive, main_ns):
    (hz, enter, ready, opened, extracted, spawn, started, exited, clean, decode, read, create_close,
     write, permissions, mkdir, compressed, total, size, calls, files, nodes) = struct.unpack('<21q', raw)
    require(hz == 10**9 and calls > 0 and elapsed <= after-before
            and before <= enter <= ready <= opened <= extracted <= spawn <= started <= exited <= clean <= after,
            '错钟、旧壳或启动记录不完整')
    require([compressed, total, size, files, nodes] ==
            [archive[k] for k in ('compressed', 'raw', 'file_bytes', 'files', 'nodes')], '壳载荷不符')
    # Process.Start 返回与子进程真正开始执行存在重叠，不把剩余窗口称为纯加载器成本。
    rest = extracted - opened - decode - read - create_close - write - permissions - mkdir
    parts = dict(outside_shell=elapsed-(clean-enter), setup=ready-enter, resource_open=opened-ready,
                 input=read, brotli=decode, create_close=create_close, write=write, mkdir=mkdir,
                 permissions=permissions, validate_and_other=rest, arguments=spawn-extracted,
                 spawn=started-spawn, main_through_shutdown=main_ns, child_load_and_exit_other=exited-started-main_ns,
                 cleanup=clean-exited)
    require(main_ns > 0 and min(parts.values()) >= 0 and sum(parts.values()) == elapsed, '阶段不守恒')
    return dict(parts_ns=parts, extract_ns=extracted-opened, child_ns=exited-started,
                decoder_calls=calls, ticks=list(struct.unpack('<21q', raw)))


def rounds(one, labels):
    orders = list(itertools.permutations(labels)) * 2
    for k in labels:
        one(k)
    rows = [{k: one(k) for k in order} for order in orders]
    # 共用三臂时间门，私壳对照中 cp 槽指实际单文件，不是 CPython。
    mapping = dict(zip(labels, ('cp', 'A', 'B')))
    normalized = [{mapping[k]: v for k, v in row.items()} for row in rows]
    result = summarize(normalized, [tuple(row) for row in normalized], 'process_ns')
    return dict(blocks=rows, slots=mapping, process_ns=result)


def trial(arm, work, cmd, expected, archive):
    args, env = cmd
    if arm == 'T':
        env = dict(env, RYUPY_STAGE_TRACE='1', RYUPY_STATS='application.json')
    before = time.monotonic_ns()
    (out, err, writes), cost = sample(args, arm, env, work, False)
    after = time.monotonic_ns()
    if arm == 'T':
        stats = json.loads(writes.pop('application.json'), object_pairs_hook=no_duplicate_keys)
        require(stats['jit_methods'] == 0 and stats['alloc_bytes'] > 0, '未取得实际 AOT 统计')
        cost.update(stages(writes.pop('stages.bin'), before, after, cost['process_ns'], archive,
                           round(stats['main_ms']*10**6)), stats=stats, bracket_ns=[before, after])
    require((out, err, writes) == expected, '输出、清理或副作用不符')
    return cost


def build(cli, name, mode, arm, work, logs, luhn, expected):
    home = work/arm
    home.mkdir()
    probe = home/'诊断 产物'/'entry'
    extra = {}

    def audit(data, inner, binary):
        extra['inventory'] = measure(data, inner, arm == 'B', logs)
        if mode == 'onefile':
            archive = republish(ROOT/'runtime/RyuPy.OneFile', data, binary, home/'mirror', probe, entry=b'entry')
            require(archive['file_bytes'] == sum(extra['inventory']['components'].values())
                    and sha256(binary) != sha256(probe) and not (home/'mirror').exists(), '载荷或壳身份错误')
            extra.update(archive=archive, probe_sha256=sha256(probe))

    binary, proof = prepare(cli, name, mode, home, logs, luhn, trim=arm == 'B', inspect=audit)
    if mode == 'standalone':
        require(proof['bytes'] == sum(extra['inventory']['components'].values()), '目录所占字节错误')
    # A 指普通环境，两个产物都不带任何实验归约开关。
    witness = observe(binary, name, mode, 'A', home, logs, proof, expected, ordinary=True)
    return binary, probe, dict(product=proof, observed=witness, **extra)


def missing_shim(binary, args, work, proof):
    # 仅对一次性已测完的目录产品；先移出，再原样复位，拒绝宿主碰巧能代替缺件。
    shim = binary.parent/'internal'/proof['meta']['shim']
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        cwd = Path(tmp)
        held = cwd.parent/('held-' + cwd.name)
        shim.rename(held)
        try:
            env = dict(runtime('A'), HOME=tmp, TMPDIR=tmp, XDG_CACHE_HOME=tmp+'/.cache')
            test = subprocess.run([binary, *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=30)
            require(test.returncode != 0 and not test.stdout and test.stderr, '缺桥时未拒绝，或出现意外输出')
            return dict(returncode=test.returncode, stderr_sha256=hashlib.sha256(test.stderr).hexdigest())
        finally:
            held.rename(shim)
            require(sha256(shim) == proof['images']['shim'], '反例前后桥不一致')


def experiment(cli, luhn, name, mode, out):
    logs = out/(name+'-'+mode)
    logs.mkdir()
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        work = Path(tmp)
        main = source(work/'oracle', name, luhn)
        env = dict(CHILD, PYTHONPATH=str(main.parent/'external') if name != 'controls' else '')
        args = CASES[name][0]
        cp = [PYTHON, '-SB', main, *args], env
        expected, _ = sample(cp[0], 'cp', env, work, False)
        require(expected[0] and expected[1:] == (b'', {}), 'CP 无输出或有副作用')
        require(hashlib.sha256(expected[0]).hexdigest() == ORACLE[name], '同版原始业务输出变化')
        (logs/'oracle.stdout').write_bytes(expected[0])
        products = {k: build(cli, name, mode, k, work, logs/k, luhn, expected) for k in 'AB'}
        proof = {k: products[k][2] for k in 'AB'}
        compare(proof['A']['inventory'], proof['B']['inventory'])
        witness = [{k: v for k, v in record['observed'].items() if k != 'images'} for record in proof.values()]
        require(witness[0] == witness[1], '裁剪后出现不同桥调用或执行路径')
        commands = {'cp': cp}
        for k, (binary, _, _) in products.items():
            commands[k] = [binary, *args], runtime('A')
        official = rounds(lambda k: trial(k, work, commands[k], expected, None), ('cp', 'A', 'B'))
        diagnostics = {}
        for k, (binary, probe, info) in products.items():
            if mode == 'onefile':
                shell = [probe, *args], runtime('A')
                diag = dict(S=commands[k], I=shell, T=shell)
                diagnostics[k] = rounds(lambda a: trial(a, work, diag[a], expected, info['archive']), 'SIT')
                require(sha256(probe) == info['probe_sha256'], '私壳被替换')
            else:
                info['missing_shim'] = missing_shim(binary, args, work, info['product'])
                require(linked_files(binary.parent/'internal') == info['product']['libraries'], '动态库被替换')
            require(sha256(binary) == info['product']['public'], '产品被替换')
        return dict(products=proof, official=official, diagnostic_only=diagnostics,
                    oracle_sha256=hashlib.sha256(expected[0]).hexdigest())


def finish(cases):
    groups = {case: values['official'] for case, values in cases.items()}
    for case, values in cases.items():
        groups.update({case+'-probe-'+k: r for k, r in values['diagnostic_only'].items()})
    failed = [k for k, v in groups.items() if v['process_ns']['drift_failures']]
    if failed:
        for v in groups.values():
            v['process_ns']['paired_B_over_A'] = None
    return dict(complete=True, failed_drift=failed, timing_status='unstable-no-result' if failed else 'diagnostic-only')


def run(cli, archive, out, scope):
    require(__debug__ and sys.implementation.name == 'cpython' and sys.version_info[:3] == (3, 12, 13)
            and not out.is_relative_to(ROOT) and not sys.gettrace() and not sys.getprofile(), '预言或工作目录不符')
    require(scope in ('original', 'all') and cli == ROOT/'target/release/ryupy'
            and not any(k.startswith(('RYUPY_', 'LD_', 'DYLD_')) for k in os.environ), '范围或环境不洁')
    require(subprocess.check_output(['dotnet', '--version'], text=True, timeout=30).strip() == '10.0.403',
            'SDK 变动')
    identity = candidate_identity(ROOT)
    require(identity['head'] == os.environ['GITHUB_SHA'] and not identity['status'], '提交或源码变更')
    luhn = package(archive)
    inputs = dict(cli=cli, python=PYTHON, luhn=archive)
    tools = {k: sha256(path) for k, path in inputs.items()}
    out.mkdir()
    cases = {}
    report = dict(head=identity['head'], scope=scope, tools=tools, cases=cases, dynamic_coverage='partial',
                  complete=False, promotion=False, drift_limit=DRIFT_LIMIT, timing_status='incomplete')
    write_json(out/'startup.json', report)
    for name in (CASES if scope == 'all' else ['original']):
        for mode in ('standalone', 'onefile'):
            case = name+'-'+mode
            cases[case] = experiment(cli, luhn, name, mode, out)
            write_json(out/'startup.json', report)
            print('checked', case, flush=True)
        require(cases[name+'-standalone']['oracle_sha256'] == cases[name+'-onefile']['oracle_sha256'],
                '不同形态输入结果漂移')
    require(candidate_identity(ROOT) == identity and tools == {k: sha256(path) for k, path in inputs.items()},
            '完成时输入或提交变化')
    report.update(finish(cases))
    write_json(out/'startup.json', report)


if __name__ == '__main__':
    run(*(Path(s).resolve() for s in sys.argv[1:4]), sys.argv[4])
