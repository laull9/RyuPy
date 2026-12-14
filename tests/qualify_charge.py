"""Opt-in Linux whole-project cost qualification only. No changes to product or scored driver."""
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
from types import SimpleNamespace
from unittest.mock import patch

import project_cost as pc
from project_cost import require
from project_gate_contract import GateError, audit_sources, load_inputs
from run_projects_baseline import source_dirs
from run_projects_gate import ROOT, candidate_identity, executable
from run_projects_onefile import build, host_rid

BASE = '0d4f1318def0d1957ccb9b645fe4b13328dd5eef'
FILES = ['.github/workflows/qualify-charge.yml', 'tests/qualify_charge.py']
# 49196826890 archive 16712666725. Recheck against fresh CP; not a substitute for the current oracle.
EXPECTED = {
    'sortedcontainers': ('2.4.0', 'd2d4fb2e49d5416a3500ed16822ffe3fd7b14f1736ee9d60a6745dcf3be85f45'),
    'tomli': ('2.0.1', 'd4a68402aa675c8b3d0f839bac01c87346f9c01baf49c2a27ce9e54f27b1b3bd'),
    'tabulate': ('0.9.0', '95db25d24eea531e43aa75dcb084c7422afa0364d4e46ad15c45de813d45cf95'),
}


def reap_usage(process, target):
    """Linux 单线程下只回收本次启动的 PID。包括它已 wait 的子进程，不包括分离进程。"""
    # WNOWAIT 不回收：在 PID 尚不可复用时取退出时 IO，随后只调用一次 wait4。
    state = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
    require(state.si_pid == process.pid, '退出 PID 不匹配')
    try:
        lines = Path(f'/proc/{process.pid}/io').read_text('ascii').splitlines()
        io = {k: int(v) for k, v in (line.split(':', 1) for line in lines)}
        target['io'] = {k: io[k] for k in ('rchar', 'wchar', 'syscr', 'syscw',
                                           'read_bytes', 'write_bytes', 'cancelled_write_bytes')}
    except (OSError, KeyError, ValueError):
        target['io'] = None  # 不可读不是 0；不以 ru_inblock 推算字节。
    pid, status, usage = os.wait4(process.pid, 0)
    process.returncode = os.waitstatus_to_exitcode(status)
    require(pid == process.pid, '回收了意外的进程')
    # 不允许仍存活的同组 worker 混入后一轮；已脱离会话的进程不可据此排除。
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        pass
    else:
        raise GateError('目标退出后进程组仍存在，拒绝计费')
    target.update(user_us=round(usage.ru_utime * 1e6), system_us=round(usage.ru_stime * 1e6),
                  max_single_rss_kib=usage.ru_maxrss, minor_faults=usage.ru_minflt,
                  major_faults=usage.ru_majflt, block_in=usage.ru_inblock,
                  block_out=usage.ru_oublock, voluntary_switches=usage.ru_nvcsw,
                  involuntary_switches=usage.ru_nivcsw)
    return process.returncode


def usage_summary(rows):
    """全进程对同块 CP 的绝对差。不把 IO 块数当字节，不从 wall 减 CPU 推断等待。"""
    def series(arm, metric):
        return [r[arm][metric] for r in rows]

    def compare(values, oracle):
        deltas = [x - y for x, y in zip(values, oracle, strict=True)]
        mid = len(rows) // 2
        return dict(median=statistics.median(values), delta=statistics.median(deltas),
                    first_delta=statistics.median(deltas[:mid]), last_delta=statistics.median(deltas[mid:]))

    def cpu(arm):
        return [r[arm]['user_us'] + r[arm]['system_us'] for r in rows]

    summary = {}
    for arm in rows[0]:
        summary[arm] = {metric: compare(series(arm, metric), series('oracle', metric))
                        for metric in rows[0][arm] if metric != 'io'}
        summary[arm]['cpu_us'] = compare(cpu(arm), cpu('oracle'))
    io_complete = all(item['io'] is not None for row in rows for item in row.values())
    if io_complete:
        for arm in summary:
            summary[arm]['io'] = {
                k: compare([row[arm]['io'][k] for row in rows], [row['oracle']['io'][k] for row in rows])
                for k in rows[0][arm]['io']}
    return dict(schema=1, io_complete=io_complete, timing=False, promotion=False,
                scope='linux-wait4-whole-process-including-reaped-descendants',
                blocks=rows, summary=summary)


def charged(command, mode, env, root, streaming):
    """Use the exact same driver; only its Popen.wait is replaced, outside all timed blocks."""
    usage = {}

    class Target(subprocess.Popen):
        def wait(self, timeout=None):
            if self.returncode is not None:
                return self.returncode
            require(timeout is None, 'unexpected timeout argument')
            return reap_usage(self, usage)

    proxy = SimpleNamespace(Popen=Target, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE)
    with patch.object(pc, 'subprocess', proxy):
        actual, _ = pc.sample(command, mode, env, root, streaming)
    require(pc.subprocess is subprocess and usage['user_us'] + usage['system_us'] > 0, 'reaper missing')
    return actual, usage


def selfcheck(root):
    def cmd(code):
        return [sys.executable, '-ISB', '-c', code]
    worker = cmd('import time\nt=time.process_time()\nwhile time.process_time()-t<0.05:pass\nprint(777)')
    launcher = cmd(f'import subprocess;subprocess.run({worker!r},check=True)')
    with subprocess.Popen(cmd('sum(range(2000000))')) as sibling:
        out, u = charged(launcher, 'onefile', {}, root, False)
        require(out == (b'777\n', b'', {}) and u['user_us'] + u['system_us'] >= 50000, 'worker lost')
        require(os.waitid(os.P_PID, sibling.pid, os.WEXITED | os.WNOWAIT).si_pid == sibling.pid,
                'other process consumed')
    for code in ['raise SystemExit(7)', 'import os,signal;os.kill(os.getpid(),signal.SIGTERM)']:
        try:
            charged(cmd(code), 'oracle', {}, root, False)
        except GateError as exc:
            require('退出码' in str(exc), 'wrong error')
        else:
            raise GateError('bad process accepted')
    return u


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def check_identity():
    ident = candidate_identity(ROOT)
    require(not ident['status'] and ident['head'] == os.environ['GITHUB_SHA'], 'not clean HEAD')
    require(git('show', '-s', '--format=%P', 'HEAD') == BASE, 'wrong parent')
    require(git('diff', '--no-renames', '--name-only', BASE, 'HEAD').splitlines() == FILES, 'scope')
    require(git('diff', '--diff-filter=A', '--name-only', BASE, 'HEAD').splitlines() == FILES, 'add-only')
    return ident


def make_case(name, rows, source, root, store, cli, python, env, archive):
    dest = root / name
    evidence = dest / 'evidence'
    evidence.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        work = Path(tmp)
        local = work / 'sources'
        (local / '_dist').mkdir(parents=True)
        for row in rows:
            pkg = row['pypi'] + '-' + row['version']
            tar = archive[row['pypi'], row['version']]
            shutil.copytree(store / pkg, local / pkg)
            shutil.copyfile(store / '_dist' / tar, local / '_dist' / tar)
        _, paths = audit_sources(ROOT, local, rows)
        entry = work / source.name
        shutil.copyfile(source, entry)
        info, binary = build(cli, entry, paths, work / 'build', evidence, env)
        require(binary is not None, f'{name}: {info}')
        dist = work / 'build' / (entry.stem + '.dist')
        inner = dest / '搬迁 directory' / entry.stem
        outer = dest / '搬迁 onefile' / entry.stem
        shutil.copytree(dist, inner.parent)
        outer.parent.mkdir()
        shutil.copy2(binary, outer)
        require(pc.digest(outer) == pc.digest(binary) and pc.digest(inner) == pc.digest(dist / entry.stem),
                'relocation hash mismatch')
    require(not work.exists(), 'workspace left behind')
    owner = pc.product(inner.parent, entry.stem, [r['import'] for r in rows])
    child = dict(PATH='', LC_ALL='C.UTF-8', NO_COLOR='1')
    arms = {'oracle': pc.cp_arm(python, source, source_dirs(rows, store), child),
            'standalone': ([inner], child), 'onefile': ([outer], child)}
    return arms, dict(build=info, owner=owner, source=source.relative_to(ROOT).as_posix())


def images(arms):
    return {mode: pc.digest(cmd[0]) for mode, (cmd, _) in arms.items()}


def drift(series):
    early = statistics.median(series[:6])
    late = statistics.median(series[6:])
    return abs(late / early - 1) if early > 0 else None


def screen(wall, usage):
    shifts = {}
    for arm in wall[0]:
        metrics = ['process_ns'] + (['batch_ns'] if 'batch_ns' in wall[0][arm] else [])
        for metric in metrics:
            shifts[arm + '/' + metric] = drift([r[arm][metric] for r in wall])
        shifts[arm + '/cpu_us'] = drift([r[arm]['user_us'] + r[arm]['system_us'] for r in usage])
    return dict(first_last_drift=shifts, comparable=all(x is not None and x <= .10 for x in shifts.values()))


def main():
    require(host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
            and sys.implementation.name == 'cpython' and __debug__, 'host')
    root = Path(os.environ['RUNNER_TEMP']) / 'charge-evidence'
    root.mkdir()
    ident = check_identity()
    cli, python, dotnet = executable('target/release/ryupy'), Path(sys.executable).resolve(), executable('dotnet')
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'TMPDIR', 'DOTNET_ROOT') if k in os.environ}
    env.update(LC_ALL='C.UTF-8', NO_COLOR='1', MSBUILDDISABLENODEREUSE='1',
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1', UseSharedCompilation='false')
    sdk = subprocess.check_output([dotnet, '--version'], cwd=root, env=env, text=True).strip()
    require(sdk == '10.0.403', 'SDK')
    tools = {str(p): pc.digest(p) for p in (cli, python, dotnet)}
    store = ROOT / 'third_party/projects'
    _, rows = load_inputs(ROOT)
    selected = [r for r in rows if r['id'] in EXPECTED]
    require([r['id'] for r in selected] == list(EXPECTED), 'selection')
    for r in selected:
        require((r['version'], r['deps']) == (EXPECTED[r['id']][0], '-'), 'manifest')
    audit, _ = audit_sources(ROOT, store, selected)
    archives = {(a, b): c for line in (ROOT / 'tests/projects/lock.tsv').read_text().splitlines()
                if line.strip() and not line.startswith('#') for a, b, c, *_ in [line.split('\t')]}
    jobs = [(r['id'], [r], ROOT / 'tests/projects' / r['entry']) for r in selected]
    jobs.append(('batch_report', selected, ROOT / 'tests/projects/probes/batch_report.py'))
    cases = {}
    report = dict(schema=1, product=BASE, harness=ident['head'], sdk=sdk, tools=tools,
                  lock={k: v['archive_sha256'] for k, v in audit.items()},
                  subset_only=True, promotion=False, cache='not flushed; new temp each process',
                  complete=False, cases=cases)
    pending = {}
    for name, group, src in jobs:
        arms, case = make_case(name, group, src, root, store, cli, python, env, archives)
        cases[name] = case
        case['images'] = images(arms)
        pending[name] = (arms, name == 'batch_report')
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    require(os.sched_getaffinity(0) == {cpu}, 'CPU pin failed')
    report['cpu'] = cpu
    expected = {}
    for name, (arms, stream) in pending.items():
        command, child = arms['oracle']
        oracle, _ = pc.sample(command, 'oracle', child, root, stream)
        require(not oracle[1] and not oracle[2], 'unexpected stderr/files')
        sha = hashlib.sha256(oracle[0]).hexdigest()
        if not stream:
            require(sha == EXPECTED[name][1], 'fresh CP diverged')
        expected[name] = oracle
        cases[name]['stdout_sha256'] = sha
        cases[name]['wall'] = pc.benchmark(arms, root, stream, {k: oracle[:2] for k in arms})
    # No reaper instrumentation until ALL ordinary wall samples have finished.
    report['selfcheck'] = selfcheck(root)
    for name, (arms, stream) in pending.items():
        rows = []
        for order in list(itertools.permutations(arms)) * 2:
            block = {}
            for mode in order:
                command, child = arms[mode]
                actual, block[mode] = charged(command, mode, child, root, stream)
                require(actual == expected[name], f'{name}/{mode}: divergent result')
            rows.append(block)
        case = cases[name]
        require(images(arms) == case['images'], 'image changed')
        case['usage'] = usage_summary(rows)
        case['screen'] = screen(case['wall']['blocks'], rows)
        case['storage_io'] = 'unavailable' if not case['usage']['io_complete'] else 'accounting-only'
        if case['usage']['io_complete'] and any(
                r[mode]['io']['read_bytes'] == 0 for r in rows for mode in arms):
            case['storage_io'] = 'zero-read-or-cache-no-ratio'
    require(check_identity() == ident and audit_sources(ROOT, store, selected)[0] == audit, 'input changed')
    require(all(pc.digest(Path(p)) == value for p, value in tools.items()), 'tool changed')
    require(os.sched_getaffinity(0) == {cpu}, 'CPU affinity changed')
    report['complete'] = True
    report['all_comparable'] = all(c['screen']['comparable'] for c in cases.values())
    (root / 'qualification.json').write_text(json.dumps(report, indent=2) + '\n')
    print('complete, timing and CPU drift check:', report['all_comparable'], 'not a promotion')


if __name__ == '__main__':
    main()
