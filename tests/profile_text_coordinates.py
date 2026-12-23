"""可选同提交双臂试验；同一 CLI、完全相同的应用 CIL（除 COFF 时间），只换 Release Runtime。"""
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from urllib.parse import unquote

from project_cost import allocation_record, allocations, cp_arm, product, sample, require, warning_paths
from project_gate_contract import audit_sources, load_inputs, stderr_matches
from run_projects_gate import ROOT, candidate_identity, write_json
from run_projects_onefile import build, sha256
from instance_class.contract import pe_timestamp_equivalence

TESTS = ROOT / 'tests/projects'
STORE = ROOT / 'third_party/projects'
ORIGINALS = ('tomli', 'sortedcontainers', 'tabulate')
MODES = ('standalone', 'onefile')
CASES = (('unicode_coordinates', ()), ('docopt', ('docopt',)), ('markdown', ('markdown',)),
         *((name, (name,)) for name in ORIGINALS), ('batch_report', ORIGINALS))


def prepare(cli, arm, runtime, work, dest, src, paths, roots, logs, env):
    """保存两个可搬迁形态，核实真正输入 ILC 的两个文件，不能只信开关或最终文件名。"""
    out = work / arm
    logs.mkdir(parents=True)
    detail, shell = build(cli, src, paths, out, logs, dict(env, RYUPY_RUNTIME_DIR=str(runtime)))
    require(shell is not None, f'{src.name} {arm} 构建失败：{detail}')
    attempt, = (out / (src.stem + '.build')).glob('attempt-*')
    xml = ET.parse(attempt / 'ryupy-aot-0/host/Host.csproj')
    require(xml.findtext('.//PublishAot') == 'true', '没有使用 NativeAOT')
    for name in ('RyuPy.Runtime', src.stem):
        dll = attempt / (name + '.dll')
        hint, = xml.findall(f'.//Reference[@Include="{name}"]/HintPath')
        require(not dll.is_symlink() and Path(unquote(hint.text)).samefile(dll), 'ILC 引用不是本轮输入')
    require((attempt/'RyuPy.Runtime.dll').read_bytes() == (runtime/'RyuPy.Runtime.dll').read_bytes(),
            'Runtime 臂串线')
    dist = out / (src.stem + '.dist')
    detail.update(product(dist, src.stem, roots))
    standalone = dest / arm / '目录 product' / src.stem
    onefile = dest / arm / '单文件 product' / src.stem
    shutil.copytree(dist, standalone.parent)
    onefile.parent.mkdir()
    shutil.copy2(shell, onefile)
    return dict(standalone=standalone, onefile=onefile), detail, (attempt / (src.stem + '.dll')).read_bytes()


DRIFT_LIMIT = 1.10


def summarize(blocks, orders, key):
    """固定双向漂移屏障，不能选择更有利的时段或顺序。"""
    arms = ('cp', 'A', 'B')
    require(len(blocks) == len(orders) == 12 and all(
        type(row[arm][key]) is int and row[arm][key] > 0 for row in blocks for arm in arms),
        '计时样本不完整')
    costs = [block['B'][key] / block['A'][key] for block in blocks]
    drift = {arm: statistics.median(row[arm][key] for row in blocks[6:])
             / statistics.median(row[arm][key] for row in blocks[:6]) for arm in arms}
    first = statistics.median(costs[:6])
    last = statistics.median(costs[6:])
    order_cost = {label: statistics.median(value for value, order in zip(costs, orders)
                                          if order.index(label[0]) < order.index(label[1]))
                  for label in ('AB', 'BA')}
    checks = dict(drift, paired_halves=last / first, order=order_cost['AB'] / order_cost['BA'])
    failed = [label for label, value in checks.items() if not 1 / DRIFT_LIMIT <= value <= DRIFT_LIMIT]
    return dict(late_over_early=drift, median={arm: statistics.median(row[arm][key] for row in blocks)
                                              for arm in arms}, first_half=first, last_half=last,
                by_order=order_cost, drift_failures=failed,
                status='unstable-no-result' if failed else 'diagnostic-only',
                paired_B_over_A=None if failed else statistics.median(costs))


def original_streams(evidence, src):
    """取同轮原版门输出，不接受另一台机器、另一提交或上次运行的答案。"""
    copied = Path(json.loads((evidence / 'cp.json').read_bytes())['command'][-1])
    require(copied.parent.parent == evidence.parent and copied.name == src.name
            and not copied.parent.exists(), '冻结门临时输入或清理状态不符')
    streams = {arm: tuple((evidence / f'{arm}.{key}').read_bytes() for key in ('stdout', 'stderr'))
               for arm in ('cp', 'native')}
    stdout, stderr = streams['cp']
    streams['cp'] = stdout, warning_paths(stderr, copied.parent / 'sources', STORE)
    return streams


def orders():
    return list(itertools.permutations(('cp', 'A', 'B'))) * 2


def finish(report):
    """完整取证后才计算配对比；其余共享 summarize 的试验不受影响。"""
    cases = report['cases']
    require(set(cases) == {name for name, _ in CASES}, '缺少坐标对照项')
    missing = []
    summaries = []
    for name, case in cases.items():
        for mode in MODES:
            result = case[mode]
            if name in ORIGINALS or name == 'batch_report':
                for arm in ('A', 'B'):
                    if 'process' not in result['stats'].get(arm, {}):
                        missing.append([name, mode, arm])
            blocks = result['blocks']
            result['summary'] = {key: summarize(blocks, orders(), key) for key in blocks[0]['A']}
            summaries.extend(result['summary'].values())
    unstable = any(row['drift_failures'] for row in summaries)
    report['allocation_audit'] = dict(complete=not missing, unknown=missing, timing=False,
                                      attribution='unknown', onefile_stdout_backpressure=True)
    report['complete'] = not missing
    report['timing_status'] = ('incomplete' if missing else
                               'unstable-no-result' if unstable else 'diagnostic-only')
    report['consistent_decrease'] = None
    if missing or unstable:
        for row in summaries:
            row['paired_B_over_A'] = None
            row['status'] = report['timing_status']
        return
    # 只对组合 64 次批处理及整进程看双向趋势，不把短 CLI 的启动当吞吐。
    report['consistent_decrease'] = all(
        max(row['first_half'], row['last_half'], *row['by_order'].values()) < 1
        for mode in MODES for key in ('batch_ns', 'process_ns')
        for row in [cases['batch_report'][mode]['summary'][key]])


def observe(oracle, binary, mode, child, tmp, streaming, expected, before):
    """独立进程，观察轮不返回墙钟。只在 OneFile 声称检查了内层路径继承。"""
    if mode == 'onefile':
        return allocations({'oracle': oracle, 'onefile': ([binary], child)}, tmp, streaming,
                           expected, before)
    require(mode == 'standalone' and 'RYUPY_STATS' not in child, '目录观察臂不正确')
    with tempfile.TemporaryDirectory(dir=tmp) as private:
        target = Path(private) / 'stats.json'
        require(not os.listdir(private) and Path(private).stat().st_mode & 0o777 == 0o700,
                '统计目录非私有空目录')
        actual, _ = sample([binary], mode, dict(child, RYUPY_STATS=str(target)), tmp, streaming)
        require(actual == expected, '统计轮目录输出改变')
        record = allocation_record(target)
    require(not os.path.lexists(private), '统计路径残留')
    return dict(image_sha256=before[0], source_sha256=before[1], process=record,
                worker_env_checked=False, writer_pid='unknown')


def measure(oracle, products, mode, tmp, streaming, child, original=None, *, collect=False):
    """先取完整 CP 输出。观察、平衡交错计时、完整进程分配三轮分离。"""
    expected, _ = sample(oracle[0], 'oracle', oracle[1], tmp, streaming)
    require(expected[0], 'CP 对照无输出')
    if original:
        require(expected[:2] == original['cp'], 'CP 与冻结原门输出不符')
    images = {arm: sha256(pair[mode]) for arm, pair in products.items()}

    source_hash = sha256(oracle[0][-1])
    plain = {}

    def trial(arm, observe=False):
        command, env = oracle if arm == 'cp' else ([products[arm][mode]], child)
        output, result = sample(command, 'oracle' if arm == 'cp' else mode, env, tmp, streaming, observe)
        require(output[0] == expected[0] and stderr_matches(output[1], expected[1])
                and output[2] == expected[2], f'{arm} {mode} 结果与 CP 不同')
        if original:
            require(output[:2] == original['cp' if arm == 'cp' else 'native'], '与冻结门字节不符')
        if collect and arm != 'cp':
            require(plain.setdefault(arm, output) == output, '对照轮业务流不一致')
        return result

    controls = {arm: trial(arm, streaming) for arm in ('cp', 'A', 'B')}
    blocks = [{arm: trial(arm) for arm in order} for order in orders()]
    stats = {}
    if collect:
        for arm in ('A', 'B'):
            try:
                stats[arm] = observe(oracle, products[arm][mode], mode, child, tmp, streaming,
                                     plain[arm], (images[arm], source_hash))
            except (OSError, ValueError, KeyError, TypeError, AssertionError) as error:
                stats[arm] = dict(status='unknown', error=type(error).__name__)
    require(source_hash == sha256(oracle[0][-1]), '观察期间入口变化')
    require(images == {arm: sha256(pair[mode]) for arm, pair in products.items()}, '运行期间产品变化')
    return dict(images=images, controls=controls, blocks=blocks, stats=stats,
                stdout_sha256=hashlib.sha256(expected[0]).hexdigest(), frozen_checked=bool(original))


def run(cli, runtimes, output):
    identity = candidate_identity(ROOT)
    require(not identity['status'] and identity['head'] == os.environ['GITHUB_SHA'], '候选源码不洁或版本变化')
    python = Path(sys.executable).resolve()
    require(sys.implementation.name == 'cpython' and sys.version_info[:3] == (3, 12, 13),
            '固定 CPython 不符')
    env = {key: os.environ[key] for key in ('PATH', 'HOME', 'DOTNET_ROOT', 'TMPDIR') if key in os.environ}
    child = dict(LC_ALL='C.UTF-8', NO_COLOR='1', PATH='')
    env.update(LC_ALL='C.UTF-8', NO_COLOR='1', MSBUILDDISABLENODEREUSE='1',
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1', UseSharedCompilation='false')
    require(subprocess.check_output(['dotnet', '--version'], env=env, text=True).strip() == '10.0.403',
            '固定 SDK 不符')
    _, rows = load_inputs(ROOT)
    sources, _ = audit_sources(ROOT, STORE, rows)
    tools = {name: path / 'RyuPy.Runtime.dll' for name, path in runtimes.items()}
    tools.update(cli=cli, python=python)
    digests = {key: sha256(path) for key, path in tools.items()}
    require(digests['A'] != digests['B'], '基线与候选 Runtime 相同')
    frozen = output.parent / 'onefile-evidence'
    base = json.loads((frozen / 'run.json').read_bytes())
    score = json.loads((frozen / 'summary.json').read_bytes())
    require(base['head'] == identity['head'] and base['sources'] == sources
            and all(base['tools'][str(tools[key])] == digests[key] for key in ('cli', 'python'))
            and score['valid'] and score['denominator'] == len(score['results']) == len(rows) == 20
            and [r['id'] for r in score['results']] == [r['id'] for r in rows], '原 20 项来源有误')
    report = dict(head=identity['head'], frozen_summary_sha256=sha256(frozen / 'summary.json'), host='linux-x64', tools=digests, complete=False,
                  promotion=False, timing_drift='not-certified', symmetric_limit=DRIFT_LIMIT,
                  timing_status='incomplete', mode='experimental-text-coordinates', cases={})
    output.mkdir()
    target = output / 'coordinates.json'
    write_json(target, report)
    for name, ids in CASES:
        selected = [r for r in rows if r['id'] in ids]
        require(len(selected) == len(ids), '上游输入缺失')
        src = TESTS / (selected[0]['entry'] if len(ids) == 1 else f'probes/{name}.py')
        original = None
        if len(ids) == 1:
            result, = [r for r in score['results'] if r['id'] == name]
            require(result['status'] == 'native', '原门入口已退化，不能做基线')
            original = original_streams(frozen / name / 'evidence', src)
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            dest = Path(tmp)
            entries, details, inputs = {}, {}, {}
            with tempfile.TemporaryDirectory(dir=dest) as build_root:
                work = Path(build_root)
                local = work / 'sources'
                (local / '_dist').mkdir(parents=True)
                for row in selected:
                    require(row['deps'] == '-', '试验需复核新依赖')
                    package = row['pypi'] + '-' + row['version']
                    shutil.copytree(STORE / package, local / package)
                # 使用与原门相同的固定归档，并逐文件核对展开树。
                for line in (TESTS/'lock.tsv').read_text().splitlines():
                    if line.strip() and not line.startswith('#'):
                        package, version, archive, *_ = line.split('\t')
                        if (local / (package + '-' + version)).exists():
                            shutil.copyfile(STORE/'_dist'/archive, local/'_dist'/archive)
                _, paths = audit_sources(ROOT, local, selected)
                entry = work / src.name
                shutil.copyfile(src, entry)
                for arm in ('A', 'B'):
                    entries[arm], details[arm], inputs[arm] = prepare(
                        cli, arm, runtimes[arm], work, dest, entry, paths,
                        [r['import'] for r in selected], output / f'{name}-{arm}' / 'evidence', env)
                # 仅对应用 PE 屏蔽时间戳；Runtime 必须不同，并已核实各自完整物理字节。
                proof = pe_timestamp_equivalence(inputs['A'], inputs['B'])
                require(details['A']['emitted'] == details['B']['emitted'], '两臂发射模块不同')
            require(not work.exists(), '未删除构建输入')
            oracle = cp_arm(python, src, audit_sources(ROOT, STORE, selected)[1], child)
            case = report['cases'][name] = dict(cil=proof, products=details)
            for mode in MODES:
                case[mode] = measure(oracle, entries, mode, dest, name == 'batch_report', child, original,
                                     collect=name in ORIGINALS or name == 'batch_report')
                write_json(target, report)
                print(name, mode, 'observed', flush=True)
    require(sha256(frozen / 'summary.json') == report['frozen_summary_sha256'], '冻结门报告被修改')
    require(candidate_identity(ROOT) == identity and audit_sources(ROOT, STORE, rows)[0] == sources
            and {key: sha256(path) for key, path in tools.items()} == digests, '试验期间身份漂移')
    finish(report)
    write_json(target, report)
    require(report['complete'], '独立分配收据缺失或无效；本次实验无结论')


if __name__ == '__main__':
    cli_path, baseline, candidate, root = map(lambda value: Path(value).resolve(), sys.argv[1:])
    require(not root.is_relative_to(ROOT), '证据不能写在仓库内')
    run(cli_path, dict(A=baseline, B=candidate), root)
