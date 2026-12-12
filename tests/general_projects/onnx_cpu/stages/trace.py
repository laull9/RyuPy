"""热页缓存新进程，分开报告未改产品、同载荷诊断壳关闭和开启的原始时间。"""
from contextlib import ExitStack
import json
import os
import random
import shutil
import struct
from statistics import median

from ..report_pair import audit, first, same, CONFIG, SEED, summarize
from .pack import republish


def phases(path, timing, package, stamps):
    (hz, enter, ready, opened, extracted, spawn, started, exited, clean, decode, read,
     create_close, write, permissions, mkdir, compressed, raw, file_bytes, calls, files,
     nodes) = struct.unpack('<21q', path.read_bytes())
    before, marker, after = stamps
    assert hz == 10**9 and calls > 0
    assert before <= enter <= ready <= opened <= extracted <= spawn <= started <= marker <= exited <= clean <= after
    assert [compressed, raw, file_bytes, files, nodes] == [
        package[k] for k in ('compressed', 'raw', 'file_bytes', 'files', 'nodes')]
    rest = extracted - opened - decode - read - create_close - write - permissions - mkdir
    parts = dict(process_entry=enter-before, private_setup=ready-enter, resource_open=opened-ready,
                 resource_read=read, brotli=decode, directory=mkdir, create_close=create_close,
                 write=write, permissions=permissions, validation_tracking_rest=rest,
                 arguments=spawn-extracted, spawn=started-spawn, child_to_first=marker-started,
                 after_first=exited-marker, cleanup=clean-exited, trace_and_exit=after-clean)
    assert min(parts.values()) >= 0
    assert sum(parts.values()) == timing['exit_ns']
    assert timing['first_ns'] == marker - before
    return dict(stages_ns=parts, decoder_calls=calls, extract_ns=extracted-opened)


def schedule():
    # 每个四轮小组内，各臂在每个位置恰好一次，且有序相邻臂也恰好一次。
    rng = random.Random(SEED)
    for _ in range(5):
        arms = list('DSIT')
        rng.shuffle(arms)
        block = [''.join(arms[(j + k) % 4] for j in (0, 1, 3, 2)) for k in range(4)]
        rng.shuffle(block)
        yield from block


def contrast(rows, a, b):
    pairs = [{'order': 'AB' if r['order'].index(a) < r['order'].index(b) else 'BA',
              'A': r[a], 'B': r[b]} for r in rows]
    return {metric: dict(summarize(pairs, metric),
                         delta_ns=median(r[b][metric] - r[a][metric] for r in rows),
                         max_abs_delta_ns=max(abs(r[b][metric] - r[a][metric]) for r in rows))
            for metric in ['first_ns', 'exit_ns']}


def run(api, args, inputs, work, env, oracle, cp):
    assert api.rid() == 'linux-x64' and 'RYUPY_STAGE_TRACE' not in env
    dest = args.stage_report.resolve()
    assert not dest.is_relative_to(api.ROOT) and not dest.is_relative_to(work) and not dest.exists()
    cli = args.ryupy.resolve(strict=True)
    frozen = work / 'cli-control'
    shutil.copyfile(cli, frozen)
    first(api, cp, work, env, 'oracle', 'marker', oracle, None)
    report = dict(schema=1, revision=os.getenv('GITHUB_SHA'), seed=SEED, wheels=api.PINS,
                  arms=dict(D='directory', S='stock', I='probe off', T='probe on'), builds={})
    probes = work / 'P'
    probes.mkdir()
    exe = {'I': probes / '搬迁 产品 onefile' / 'app'}
    ref = work / 'D' / '搬迁 产品 standalone' / 'internal'
    for arm, mode in [('D', 'standalone'), ('S', 'onefile')]:
        root = work / arm
        root.mkdir()
        def observe(data, dist, moved, metadata, stats, ns):
            report['builds'][arm] = audit(data, dist, moved, metadata, stats, ns, ref, False)
            if mode == 'onefile':
                package = republish(api.ROOT / 'runtime/RyuPy.OneFile', dist, moved,
                                    work / 'mirror', exe['I'])
                assert report['builds'][arm]['native_dist_bytes'] == package['file_bytes']
                report['archive'] = package
                print('完整压缩资源逐字一致', package, flush=True)
        same(frozen, cli)
        exe[arm] = api.build(cli, inputs, root, mode, env, observe=observe)
        same(frozen, cli)
    shutil.rmtree(inputs)
    config = json.loads((ref / CONFIG).read_bytes())
    exe['T'] = exe['I']
    def mode(a):
        return 'standalone' if a == 'D' else 'onefile'
    def environment(a):
        return dict(env, RYUPY_STAGE_TRACE='1') if a == 'T' else env
    for a in 'DSIT':
        sandbox = work / a
        sandbox.mkdir(exist_ok=True)
        api.verify([exe[a]], sandbox, environment(a), mode(a), oracle)
    with ExitStack() as stack:
        for a in 'DSI':
            stack.enter_context(api.readonly(exe[a].parent))
        rows = []
        for i, order in enumerate(['DSIT', 'TISD', *schedule()]):
            row = {'order': order}
            for a in order:
                stamps = []
                tag = f'trial-{i:02d}'
                timing = first(api, [exe[a]], work / a, environment(a), mode(a), tag,
                               oracle, config, stamps=stamps)
                path = work / a / (mode(a) + '-' + tag) / 'stages.bin'
                if a == 'T':
                    timing.update(phases(path, timing, report['archive'], stamps))
                else:
                    assert not path.exists()
                row[a] = timing
            if i >= 2:
                rows.append(row)
    report['rows'] = rows
    report['paired'] = {b + '_over_' + a: contrast(rows, a, b)
                        for a, b in ('DS', 'SI', 'IT', 'ST')}
    report['median_ns'] = {k: median(r['T']['stages_ns'][k] for r in rows)
                           for k in rows[0]['T']['stages_ns']}
    print('诊断分项中位数（ns）', report['median_ns'], flush=True)
    for k, result in report['paired'].items():
        print(k, result['first_ns'], flush=True)
    with dest.open('x', encoding='utf-8') as out:
        json.dump(report, out, indent=2, sort_keys=True)
