"""Opt-in Linux whole-project cost qualification only. No changes to product or scored driver."""
import hashlib
import random
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
from unittest.mock import patch

import project_cost as pc
from project_cost import require
from project_gate_contract import audit_sources, load_inputs
from run_projects_baseline import source_dirs
from run_projects_gate import ROOT, candidate_identity, executable
from run_projects_onefile import build, host_rid

BASE = '0d4f1318def0d1957ccb9b645fe4b13328dd5eef'
FILES = ['.github/workflows/steady-dose.yml', 'tests/projects/probes/report_dose.py', 'tests/steady_dose.py']
EXPECTED = {'sortedcontainers': '2.4.0', 'tomli': '2.0.1', 'tabulate': '0.9.0'}
OUTPUT = '0441b551b4a76864790b1ad65f20d54fcc077485dac25bbec4df4b842cb1c17f'
MODES = ('oracle', 'standalone')
STAGES = ('records', 'join_parse', 'ordered_insert', 'table')
# 9 = untouched; 10 = 1x; (11,12)..(17,18) are (2x,3x) in stage order.
CODES = tuple(range(9, 19))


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


def run(arms, mode, code, root, expected, *, verify=False, observe=False):
    command, child = arms[mode]
    prefix = 0 if code == 9 else 1000 * (code + 10 * int(verify))
    with patch.object(pc, 'SEEDS', [s + prefix for s in pc.SEEDS]):
        out, metrics = pc.sample(command, mode, child, root, True, observe=observe)
    require(out == expected, f'{mode}/{code} divergent')
    return metrics


def estimate(values):
    # Descriptive interval, resampling complete paired blocks; runner dependence is not removed.
    rng = random.Random(20261214)
    med = statistics.median
    samples = sorted(med(rng.choices(values, k=len(values))) for _ in range(5000))
    return dict(median=med(values), first=med(values[:5]), last=med(values[5:]),
                bootstrap95=[samples[125], samples[4874]], positive=sum(x > 0 for x in values))


def steady(stat, tolerance):
    mid = stat['median']
    return mid > 0 and abs(stat['last'] - stat['first']) <= tolerance * mid


def summarize(blocks):
    def series(code, mode):
        return [b[code][mode]['batch_ns'] / 1e6 for b in blocks]

    def gap(code):
        return [a - c for c, a in zip(*(series(code, m) for m in MODES), strict=True)]

    base = {}
    eligible = True
    for mode in MODES:
        old, new = series(9, mode), series(10, mode)
        ratio = estimate([y / x for x, y in zip(old, new, strict=True)])
        base[mode] = {'original_ms': estimate(old), 'one_ms': estimate(new), 'one_over_original': ratio}
        eligible &= all(steady(v, .10) for v in base[mode].values())
        eligible &= all(.90 <= x <= 1.10 for x in ratio['bootstrap95'])
    stages = {}
    for i, name in enumerate(STAGES):
        a, b = 11 + i * 2, 12 + i * 2
        data = {}
        ok = eligible
        for mode in (*MODES, 'excess'):
            y1, y2, y3 = [gap(k) if mode == 'excess' else series(k, mode) for k in (10, a, b)]
            first = estimate([v - u for u, v in zip(y1, y2, strict=True)])
            second = estimate([w - v for v, w in zip(y2, y3, strict=True)])
            slope = estimate([(w - u) / 2 for u, w in zip(y1, y3, strict=True)])
            data[mode] = dict(delta21_ms=first, delta32_ms=second, slope_ms=slope)
            ok &= all(x['bootstrap95'][0] > 0 for x in (first, second, slope))
            ok &= steady(slope, .20)
            ok &= abs(first['median'] - second['median']) <= .20 * slope['median']
        stages[name] = dict(comparable=ok, estimates=data)
    return dict(baseline_eligible=eligible, baseline=base, original_excess_ms=estimate(gap(9)),
                dose1_excess_ms=estimate(gap(10)), stages=stages)


def main():
    require(host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
            and sys.implementation.name == 'cpython' and __debug__, 'host')
    root = Path(os.environ['RUNNER_TEMP']) / 'dose-evidence'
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
        require((r['version'], r['deps']) == (EXPECTED[r['id']], '-'), 'manifest')
    audit, _ = audit_sources(ROOT, store, selected)
    archives = {(a, b): c for line in (ROOT / 'tests/projects/lock.tsv').read_text().splitlines()
                if line.strip() and not line.startswith('#') for a, b, c, *_ in [line.split('\t')]}
    base = ROOT / 'tests/projects/probes'
    products, provenance = {}, {}
    for name in ('batch_report', 'report_dose'):
        arms, case = make_case(name, selected, base / (name + '.py'), root, store, cli, python, env, archives)
        products[name] = arms
        case['images'] = images(arms)
        provenance[name] = case
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    require(os.sched_getaffinity(0) == {cpu}, 'affinity')
    require(pc.BATCH == 64 and pc.SEEDS == [11, *range(101, 109), *range(201, 265)], 'changed seeds')
    cmd, child = products['batch_report']['oracle']
    expected, _ = pc.sample(cmd, 'oracle', child, root, True)
    require(expected[1:] == (b'', {}) and hashlib.sha256(expected[0]).hexdigest() == OUTPUT, 'bad oracle')

    def product(code):
        return products['batch_report' if code == 9 else 'report_dose']

    controls = {}
    for code in CODES:
        controls[code] = {mode: run(product(code), mode, code, root, expected, verify=True, observe=True)
                          for mode in MODES}
    blocks = []
    for cycle in range(10):
        data = {}
        # Balanced Williams design, both CP-first and AOT-first exactly five times per condition.
        for offset in (0, 1, 9, 2, 8, 3, 7, 4, 6, 5):
            code = CODES[(cycle + offset) % 10]
            order = MODES if (cycle + code) % 2 else MODES[::-1]
            data[code] = {mode: run(product(code), mode, code, root, expected) for mode in order}
        blocks.append(data)
    for name, arms in products.items():
        require(images(arms) == provenance[name]['images'], 'image changed')
    require(check_identity() == ident and audit_sources(ROOT, store, selected)[0] == audit, 'inputs changed')
    require(all(pc.digest(Path(p)) == value for p, value in tools.items()), 'tool changed')
    require(os.sched_getaffinity(0) == {cpu}, 'affinity changed')
    report = dict(schema=1, base=BASE, head=ident['head'], tools=tools, cpu=cpu, sdk=sdk,
                  lock={k: v['archive_sha256'] for k, v in audit.items()},
                  mode='directory-marginal-steady-only', promotion=False, stdout=OUTPUT,
                  source=provenance, controls=controls, blocks=blocks, summary=summarize(blocks))
    (root / 'dose.json').write_text(json.dumps(report, indent=2) + '\n')
    print('complete, comparable stages:', [k for k, v in report['summary']['stages'].items() if v['comparable']])


if __name__ == '__main__':
    main()
