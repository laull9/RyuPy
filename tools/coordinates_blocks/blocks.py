"""One preregistered blocked confirmation; no runtime, capability-gate or public CLI changes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tests'))
import profile_text_coordinates as p
from project_cost import require, sample
from project_gate_contract import GateError

# Never tune counts on the confirmation run. Each repetition spawns a fresh process.
REPEATS = {'unicode_coordinates': 13, 'docopt': 13, 'markdown': 5,
           'tomli': 13, 'sortedcontainers': 13, 'tabulate': 13, 'batch_report': 7}
LIMIT = 3672
CHILD = dict(PATH='', LC_ALL='C.UTF-8', NO_COLOR='1')


def repetitions(name, mode):
    return 3 if mode == 'onefile' and name != 'batch_report' else REPEATS[name]


def pressure(folder):
    rows = {}
    for line in (folder / 'cpu.pressure').read_text().splitlines():
        label, *items = line.split()
        rows[label] = int(dict(i.split('=') for i in items)['total'])
    return {k: rows[k] for k in ('some', 'full')}


def host():
    """Current cgroup-v2 counters, system steal ticks and effective processor set."""
    start = time.monotonic_ns()
    group, = [s[3:] for s in Path('/proc/self/cgroup').read_text().splitlines() if s.startswith('0::')]
    require(group.startswith('/') and '..' not in Path(group).parts, 'invalid cgroup')
    cg = Path('/sys/fs/cgroup') / group.lstrip('/')
    stat = dict(s.split() for s in (cg / 'cpu.stat').read_text().splitlines())
    cpu = Path('/proc/stat').read_text().splitlines()[0].split()
    require(cpu[0] == 'cpu', 'missing system CPU counters')
    counters = dict(steal=int(cpu[8]), throttled=int(stat['nr_throttled']),
                    throttled_us=int(stat['throttled_usec']), **pressure(cg))
    require(all(n >= 0 for n in counters.values()), 'invalid CPU counters')
    config = dict(affinity=sorted(os.sched_getaffinity(0)),
                  online=Path('/sys/devices/system/cpu/online').read_text().strip(),
                  quota=(cg / 'cpu.max').read_text().strip(), cgroup_inode=cg.stat().st_ino)
    require(config['online'] and config['affinity'] and config['quota'], 'incomplete CPU config')
    return dict(start=start, end=time.monotonic_ns(), counters=counters, config=config)


def check_block(before, after, config):
    require(before['config'] == config == after['config'], 'CPU configuration drift')
    a, b = before['counters'], after['counters']
    elapsed = (after['start'] - before['end']) // 1000
    require(elapsed > 0 and all(b[k] >= a[k] for k in a), 'missing/reset CPU counters')
    require(all(a[k] == b[k] for k in ('steal', 'throttled', 'throttled_us')), 'steal/throttle')
    for key, percent in [('some', 5), ('full', 1)]:
        require((b[key] - a[key]) * 100 <= percent * elapsed, 'CPU PSI ' + key)


def pooled(rows, name, mode, index):
    order = p.orders()[index]
    require(len(rows) == repetitions(name, mode) and all(tuple(r) == order for r in rows),
            'unbalanced block')
    keys = {'process_ns'}
    if name == 'batch_report':
        keys.update(('ready_ns', 'first_ns', 'warmup_ns', 'batch_ns', 'stop_ns'))
    require(all(set(m) == keys and all(type(v) is int and v > 0 for v in m.values())
                for r in rows for m in r.values()), 'incomplete timings')
    # Sums of equal counts: ratios are identical to ratios of means. Raw per-process records retained.
    return {a: {k: sum(r[a][k] for r in rows) for k in sorted(keys)} for a in order}


def files(directory):
    result = {}
    for path in sorted(directory.rglob('*')):
        require(not path.is_symlink(), 'linked product')
        if not path.is_dir():
            require(path.is_file(), 'invalid product')
            result[path.relative_to(directory).as_posix()] = p.sha256(path)
    return result


def prepare(name, ids, selected, store, cli, runtimes, env, dest, output):
    require(len(selected) == len(ids), 'missing locked dependency')
    src = p.TESTS / (selected[0]['entry'] if len(ids) == 1 else f'probes/{name}.py')
    products, builds, managed = {}, {}, {}
    with tempfile.TemporaryDirectory(dir=dest) as folder:
        work = Path(folder)
        local = work / 'sources'
        (local / '_dist').mkdir(parents=True)
        for row in selected:
            require(row['deps'] == '-', 'new dependencies require review')
            key = row['pypi'], row['version']
            package = '-'.join(key)
            shutil.copytree(p.STORE / package, local / package)
            shutil.copyfile(p.STORE / '_dist' / store[key], local / '_dist' / store[key])
        _, paths = p.audit_sources(p.ROOT, local, selected)
        entry = work / src.name
        shutil.copyfile(src, entry)
        for arm in 'AB':
            products[arm], builds[arm], managed[arm] = p.prepare(
                cli, arm, runtimes[arm], work, dest, entry, paths, [r['import'] for r in selected],
                output / f'{name}-{arm}' / 'evidence', env)
        proof = p.pe_timestamp_equivalence(managed['A'], managed['B'])
        require(builds['A']['emitted'] == builds['B']['emitted'], 'emission differs')
    require(not work.exists(), 'build inputs remain')
    oracle = p.cp_arm(Path(sys.executable).resolve(), src, p.audit_sources(p.ROOT, p.STORE, selected)[1], CHILD)
    return products, oracle, dict(cil=proof, products=builds, source_sha256=p.sha256(src))


def check_receipt(output, expected, original, arm):
    require(output[0] == expected[0] and p.stderr_matches(output[1], expected[1])
            and output[2] == expected[2], 'CP byte or side-effect mismatch')
    if original:
        require(output[:2] == original['cp' if arm == 'cp' else 'native'], 'frozen mismatch')


def setup_case(oracle, products, name, mode, scratch, original):
    streaming = name == 'batch_report'
    commands = {'cp': oracle, **{a: ([products[a][mode]], CHILD) for a in 'AB'}}
    plain, controls = {}, {}
    for a, (cmd, env) in commands.items():
        plain[a], controls[a] = sample(cmd, 'oracle' if a == 'cp' else mode, env, scratch, streaming, streaming)
        check_receipt(plain[a], plain['cp'], original, a)
    payload = plain['cp'][0]
    responses = payload.splitlines(keepends=True) if streaming else [payload]
    require(payload and len(responses) == (73 if streaming else 1), 'incomplete responses')
    record = dict(repetitions=repetitions(name, mode), blocks=[], samples=[], stats={}, controls=controls,
                  images={a: p.sha256(products[a][mode]) for a in 'AB'},
                  stdout_sha256=hashlib.sha256(payload).hexdigest(),
                  response_sha256=[hashlib.sha256(b).hexdigest() for b in responses])
    return (commands, plain), record


def execute(records, jobs, config, scratch):
    end = time.monotonic() + 1800
    launched = 0
    for index, order in enumerate(p.orders()):
        for (name, mode), (commands, plain) in jobs.items():
            if time.monotonic() >= end:
                raise GateError('timing budget exhausted')
            case = records[name][mode]
            block = dict(order=order, raw=[], before=host())
            case['samples'].append(block)
            for _ in range(case['repetitions']):
                trial = {}
                for arm in order:
                    launched += 1
                    require(launched <= LIMIT and time.monotonic() < end, 'launch cap')
                    cmd, env = commands[arm]
                    actual, trial[arm] = sample(cmd, 'oracle' if arm == 'cp' else mode, env, scratch,
                                               name == 'batch_report')
                    require(actual == plain[arm], 'timed bytes changed')
                block['raw'].append(trial)
            block['after'] = host()
            check_block(block['before'], block['after'], config)
            case['blocks'].append(pooled(block['raw'], name, mode, index))
    require(launched == LIMIT and time.monotonic() <= end, 'unbalanced or timed out')


def run(cli, runtimes, output, scratch, report):
    require(sys.implementation.name == 'cpython' and sys.version_info[:3] == (3, 12, 13), 'unexpected CP')
    config = report['machine'] = host()
    require(config['config'] == report['preflight']['machine']['config'], 'host changed after preflight')
    identity = p.candidate_identity(p.ROOT)
    require(not identity['status'] and identity['head'] == os.environ['GITHUB_SHA'], 'checkout mismatch')
    frozen = output.parent / 'onefile-evidence'
    score, runs = [json.loads((frozen / f'{k}.json').read_bytes()) for k in ('summary', 'run')]
    tools = {a: folder / 'RyuPy.Runtime.dll' for a, folder in runtimes.items()}
    tools.update(cli=cli, python=Path(sys.executable).resolve(), dotnet=Path(shutil.which('dotnet')).resolve(),
                 summary=frozen / 'summary.json', run=frozen / 'run.json', lock=p.TESTS / 'lock.tsv')
    digest = report['tools'] = {k: p.sha256(f) for k, f in tools.items()}
    _, rows = p.load_inputs(p.ROOT)
    sources, _ = p.audit_sources(p.ROOT, p.STORE, rows)
    require(digest['A'] != digest['B'] and runs['head'] == identity['head'] and runs['sdk'] == '10.0.403'
            and runs['sources'] == sources and all(digest[k] == runs['tools'][str(tools[k])]
                                                   for k in ('cli','python','dotnet'))
            and score['valid'] and score['cp_passed'] == score['denominator'] == len(rows) == 20
            and [r['id'] for r in score['results']] == [r['id'] for r in rows], 'invalid frozen receipt')
    require(set(REPEATS) == set(dict(p.CASES)) and p.DRIFT_LIMIT == 1.10, 'plan drift')
    env = {k: os.environ[k] for k in ('PATH','HOME','DOTNET_ROOT','TMPDIR') if k in os.environ}
    env.update(LC_ALL='C.UTF-8', NO_COLOR='1', MSBUILDDISABLENODEREUSE='1',
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1', UseSharedCompilation='false')
    archive = {tuple(row[:2]): row[2] for line in (p.TESTS / 'lock.tsv').read_text().splitlines()
               if line.strip() and not line.startswith('#') for row in [line.split('\t')]}
    records = report['cases'] = {}
    jobs, prepared = {}, {}
    for name, ids in p.CASES:
        dest = scratch / name
        dest.mkdir()
        selected = [r for r in rows if r['id'] in ids]
        products, oracle, records[name] = prepare(name, ids, selected, archive, cli, runtimes, env, dest, output)
        original = None
        if len(ids) == 1:
            require(next(r['status'] for r in score['results'] if r['id'] == name) == 'native', 'frozen failure')
            original = p.original_streams(frozen / name / 'evidence', oracle[0][-1])
        prepared[name] = products, oracle, original
    subprocess.run(['dotnet', 'build-server', 'shutdown'], check=True, timeout=45)
    hashes = report['product_files'] = files(scratch)
    for name, (products, oracle, original) in prepared.items():
        for mode in p.MODES:
            jobs[name, mode], records[name][mode] = setup_case(oracle, products, name, mode, scratch, original)
    time.sleep(30)
    execute(records, jobs, config['config'], scratch)
    require(files(scratch) == hashes, 'product changed during timing')
    for (name, mode), (commands, plain) in jobs.items():
        if name in p.ORIGINALS or name == 'batch_report':
            record = records[name][mode]
            for arm in 'AB':
                before = record['images'][arm], records[name]['source_sha256']
                try:
                    record['stats'][arm] = p.observe(commands['cp'], commands[arm][0][0], mode, CHILD,
                                                     scratch, name == 'batch_report', plain[arm], before)
                except (OSError, ValueError, KeyError, TypeError, AssertionError) as exc:
                    record['stats'][arm] = dict(status='unknown', error=type(exc).__name__)
    require(files(scratch) == hashes and p.candidate_identity(p.ROOT) == identity
            and p.audit_sources(p.ROOT, p.STORE, rows)[0] == sources
            and all(p.sha256(f) == digest[k] for k, f in tools.items()), 'identity drift')
    p.finish(report)
    require(report['complete'] and report['timing_status'] == 'diagnostic-only', 'no result')


def identity():
    def git(*args):
        return subprocess.check_output(['git', '-C', str(p.ROOT), *args], text=True).strip()

    head = git('rev-parse', 'HEAD')
    require(head == os.environ['GITHUB_SHA'] and os.environ['GITHUB_RUN_ATTEMPT'] == '1',
            'not first checkout')
    parent, = git('show', '-s', '--format=%P', 'HEAD').split()
    changed = set(git('diff', '--name-only', parent, head).splitlines())
    require(changed and changed <= {'.github/workflows/coordinates-blocks.yml',
                                   'tools/coordinates_blocks/blocks.py',
                                   'tools/coordinates_blocks/test_blocks.py',
                                   'tools/coordinates_blocks/README.md'}, 'not isolated from production')
    return dict(head=head, tree=git('rev-parse', 'HEAD^{tree}'), production_head=parent,
                production_tree=git('rev-parse', parent + '^{tree}'), run=os.environ['GITHUB_RUN_ID'],
                scope='independent confirmation on later WIP; not a reproduction of f24e0c96')


def publish(target, report):
    pending = target.with_suffix('.pending')
    p.write_json(pending, report)
    os.replace(pending, target)


def preflight(target):
    receipt = dict(status='invalid-no-result')
    try:
        receipt.update(identity())
        receipt['machine'] = host()
        receipt['status'] = 'ready'
    except BaseException as error:
        receipt['invalid'] = type(error).__name__
        raise
    finally:
        publish(target, receipt)


def invalidate(report, error):
    # Even a late failure after partial/final finish() must not leak any paired ratio.
    report.update(complete=False, invalid=type(error).__name__, consistent_decrease=None)
    if report.get('timing_status') != 'unstable-no-result':
        report['timing_status'] = 'invalid-no-result'
    for case in report.get('cases', {}).values():
        for mode in p.MODES:
            result = case.get(mode, {})
            summary = result.pop('summary', {})
            result['drift_failures'] = {k: row['drift_failures'] for k, row in summary.items()
                                        if row.get('drift_failures')}


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--preflight':
        preflight(Path(sys.argv[2]))
        return
    cli, a, b, out = (Path(v).resolve() for v in sys.argv[1:])
    require(not out.is_relative_to(p.ROOT), 'receipt inside checkout')
    out.mkdir()
    report = dict(complete=False, timing_status='invalid-no-result', consistent_decrease=None,
                  promotion=False, timing_budget_s=1800, timing_cap=LIMIT,
                  measurement='sum of equal counts of fresh processes per block; not individual latency')
    try:
        report.update(identity())
        before = json.loads((out.parent / 'blocked-preflight.json').read_bytes())
        require(before['status'] == 'ready' and all(before[k] == report[k] for k in identity()),
                'preflight mismatch')
        report['preflight'] = before
        with tempfile.TemporaryDirectory(dir=out) as folder:
            run(cli, {'A': a, 'B': b}, out, Path(folder), report)
    except BaseException as exc:
        invalidate(report, exc)
        publish(out / 'blocks.json', report)
        raise
    publish(out / 'blocks.json', report)


if __name__ == '__main__':
    main()
