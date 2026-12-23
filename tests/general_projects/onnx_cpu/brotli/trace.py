"""同一归档四种压缩设置：正式外壳/探针分开计时，禁止以探针代替启动时间。"""
from contextlib import ExitStack
import json
import os
import platform
import shutil
from statistics import median
import subprocess

from ..report_pair import audit, first, same, CONFIG, SEED
from ..stages.trace import contrast, phases, schedule
from .pack import products, PROFILES


def orders(probe):
    # 复用阶段测试的平衡四臂表。每四轮中位置、有序相邻对都恰好一次。
    table = str.maketrans('DSIT', 'SABC')
    chosen = list(schedule())[-8:] if probe else list(schedule())
    return [order.translate(table) for order in chosen]


def environment(env, probe):
    return dict(env, RYUPY_STAGE_TRACE='1') if probe else env


def measure(api, work, exe, env, oracle, config, profiles, probe):
    rows = []
    for i, order in enumerate(['SABC', 'CBAS', *orders(probe)]):
        row = {'order': order}
        for arm in order:
            a = arm.lower() if probe else arm
            stamps = []
            tag = f'first-{i:02d}'
            timing = first(api, [exe[a]], work / a, environment(env, probe), 'onefile',
                           tag, oracle, config, stamps=stamps)
            path = work / a / ('onefile-' + tag) / 'stages.bin'
            if probe:
                timing.update(phases(path, timing, profiles[arm], stamps))
            else:
                assert not path.exists()
            row[arm] = timing
        if i >= 2:
            rows.append(row)
    return rows


def frontier(rows, profiles):
    median_ns = {a: median(r[a]['first_ns'] for r in rows) for a in PROFILES}
    def dominates(a, b):
        x, y = profiles[a]['outer_bytes'], profiles[b]['outer_bytes']
        return x <= y and median_ns[a] <= median_ns[b] and (x < y or median_ns[a] < median_ns[b])
    return [a for a in PROFILES if not any(dominates(b, a) for b in PROFILES)]


def run(api, args, inputs, work, env, oracle, cp):
    assert api.rid() == 'linux-x64' and 'RYUPY_STAGE_TRACE' not in env
    dest = args.brotli_report.resolve()
    assert not dest.is_relative_to(api.ROOT) and not dest.is_relative_to(work) and not dest.exists()
    cli = args.ryupy.resolve(strict=True)
    frozen = work / 'cli-control'
    shutil.copyfile(cli, frozen)
    first(api, cp, work, env, 'oracle', 'marker', oracle, None)
    sdk = subprocess.check_output(['dotnet', '--version'], cwd=work, text=True).strip()
    assert sdk == '10.0.403'
    report = dict(schema=1, revision=os.getenv('GITHUB_SHA'), seed=SEED, wheels=api.PINS,
                  python=platform.python_version(), sdk=sdk, builds={}, settings={
                      'S': 'CompressionLevel.Optimal',
                      **{a: f'BrotliCompressionOptions.Quality={q}' for a, q in PROFILES.items() if a != 'S'}})
    exe = {a: work / a / '搬迁 产品 onefile' / 'app' for a in 'SABCsabc'}
    ref = work / 'D' / '搬迁 产品 standalone' / 'internal'
    for arm, mode in [('D', 'standalone'), ('S', 'onefile')]:
        root = work / arm
        root.mkdir()
        def observe(data, dist, moved, metadata, stats, ns):
            build = audit(data, dist, moved, metadata, stats, ns, ref, False)
            report['builds'][arm] = build
            if mode == 'onefile':
                info = products(api.ROOT / 'runtime/RyuPy.OneFile', dist, moved, work / 'mirror', exe)
                assert build['native_dist_bytes'] == info['profiles']['S']['file_bytes']
                assert build['outer_file_bytes'] == info['profiles']['S']['outer_bytes']
                report.update(info)
        same(frozen, cli)
        exe[arm] = api.build(cli, inputs, root, mode, env, observe=observe)
        same(frozen, cli)
    shutil.rmtree(inputs)
    config = json.loads((ref / CONFIG).read_bytes())
    for a in 'DSABCsabc':
        api.verify([exe[a]], work / a, environment(env, a.islower()),
                   'standalone' if a == 'D' else 'onefile', oracle)
    profiles = report['profiles']
    with ExitStack() as stack:
        for a in 'SABCsabc':
            stack.enter_context(api.readonly(exe[a].parent))
        rows = report['rows'] = measure(api, work, exe, env, oracle, config, profiles, False)
        probe = report['probe'] = measure(api, work, exe, env, oracle, config, profiles, True)
    report['median_frontier'] = frontier(rows, profiles)
    report['paired'] = {a: contrast(rows, 'S', a) for a in 'ABC'}
    report['stages_median_ns'] = {a: {k: median(r[a]['stages_ns'][k] for r in probe)
                                     for k in probe[0][a]['stages_ns']} for a in PROFILES}
    print('体积与首响应中位数非支配臂（仅描述）', report['median_frontier'], flush=True)
    for a in PROFILES:
        print(a, profiles[a]['outer_bytes'], '首响应(ns)', median(r[a]['first_ns'] for r in rows),
              '分项(ns)', report['stages_median_ns'][a], flush=True)
        if a != 'S':
            print(a, '配对比值与差值', report['paired'][a]['first_ns'], flush=True)
    with dest.open('x', encoding='utf-8') as out:
        json.dump(report, out, indent=2, sort_keys=True)
