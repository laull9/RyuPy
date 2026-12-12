"""实验只比较相同顺序明文流；不解析路径、不测应用启动、不复用解包。"""
import json
import os
from pathlib import Path
import shutil
from statistics import median
import struct
import subprocess
import time

from ..brotli.pack import encode, tool
from ..brotli.trace import orders
from ..report_pair import SEED, audit, first, same, summarize
from ..stages.pack import dotnet, unique, mirror


METRICS = ('wall_ns', 'cpu_ns', 'peak_bytes', 'input_ns', 'decode_ns',
           'write_ns', 'compressed', 'raw', 'cpu_count')


def sample(command, root, arm, bad=False):
    path = root / 'decoded.bin'
    assert not path.exists()
    try:
        p = subprocess.run([*command, arm], cwd=root, capture_output=True, timeout=120)
        if bad:
            assert (p.returncode, p.stdout, p.stderr) == (7, b'', b'INVALID\n'), p
            return
        assert not p.returncode and not p.stderr, p
        data = dict(zip(METRICS, map(int, p.stdout.split()), strict=True))
        assert all(v >= 0 for v in data.values()) and data['wall_ns'] and data['cpu_count']
        assert data['raw'] == path.stat().st_size == (root / 'payload.raw').stat().st_size
        assert data['compressed'] == (root / ('payload.br' if arm in 'AB' else 'blocks.br')).stat().st_size
        return data
    finally:
        path.unlink(missing_ok=True)


def chunks(command, root):
    start = time.perf_counter_ns()
    subprocess.run([*command, 'pack'], cwd=root, timeout=600, check=True)
    return time.perf_counter_ns() - start


def controls(command, encoder, root):
    root.mkdir()
    raw = root / 'payload.raw'
    block = 4 << 20
    # 两个等长但内容不同的块，另有末尾短块，以同时检验重排和末尾边界。
    raw.write_bytes(b'x' * block + b'y' * block + b'last')
    encode(encoder, root, '6')
    chunks(command, root)
    for arm in 'ABCD':
        sample(command, root, arm)
    stream = root / 'payload.br'
    mono = stream.read_bytes()
    tests = 0
    for b in [mono[:-1], mono + b'X']:
        stream.write_bytes(b)
        for arm in 'AB':
            sample(command, root, arm, True)
            tests += 1
    coded = root / 'blocks.br'
    full = coded.read_bytes()
    def change(pos, n):
        return full[:pos] + struct.pack('<i', n) + full[pos+4:]
    def end(i):
        return i + 12 + struct.unpack_from('<i', full, i + 8)[0]
    i = 20
    j = end(i)
    k = end(j)
    for b in [
        b'', b'?' + full[1:], full[:-1], full + b'x', full[:j] + full[k:],
        change(8, 1), change(16, -1), change(16, 257), change(i + 4, -1),
        change(i + 8, 0), change(i + 8, block + 65537), change(k + 4, block),
        change(j, 0), full[:i] + full[j:k] + full[i:j] + full[k:],
        # 换内容再重编号：只有逐字明文比较才能发现，无归档认证承诺。
        full[:i+4] + full[j+4:k] + full[j:j+4] + full[i+4:j] + full[k:],
        full[:j+4] + full[i+4:j] + full[k:],
        change(i+8, j-i-11)[:j] + b'x' + full[j:],
    ]:
        coded.write_bytes(b)
        for arm in 'CD':
            sample(command, root, arm, True)
            tests += 1
    return tests


def measure(command, data):
    rows = []
    for i, order in enumerate(['ABCD', 'DCBA', *orders(False)]):
        row = {'order': order.replace('S', 'D')}
        for a in row['order']:
            row[a] = sample(command, data, a)
        if i >= 2:
            rows.append(row)
    medians = {a: {k: median(r[a][k] for r in rows) for k in METRICS} for a in 'ABCD'}
    pairs = {}
    for a, b in ('AB', 'AC', 'CD', 'AD'):
        # 不把流式辅助器用时记作应用首响应或退出时间。
        pairs[b + '_over_' + a] = {
            metric: summarize([{'order': 'AB' if r['order'].index(a) < r['order'].index(b) else 'BA',
                                'A': r[a], 'B': r[b]} for r in rows], metric)
            for metric in ('wall_ns', 'cpu_ns', 'peak_bytes')}
    costs = ('wall_ns', 'cpu_ns', 'peak_bytes', 'compressed')
    def better(a, b):
        return (all(medians[a][k] <= medians[b][k] for k in costs)
                and any(medians[a][k] < medians[b][k] for k in costs))
    frontier = [a for a in 'ABCD' if not any(better(b, a) for b in 'ABCD')]
    print('流式实验分项中位数', medians, '四维中位数非支配臂', frontier, flush=True)
    for name, values in pairs.items():
        print(name, values['wall_ns'], flush=True)
    return dict(rows=rows, medians=medians, paired=pairs, frontier=frontier)


def host(root):
    quota = Path('/sys/fs/cgroup/cpu.max')
    return dict(affinity=len(os.sched_getaffinity(0)), cpus=os.cpu_count(),
                cpu_max=quota.read_text().strip() if quota.is_file() else None,
                storage=subprocess.check_output(['findmnt', '-n', '-o', 'FSTYPE', '-T', root], text=True).strip(),
                free=shutil.disk_usage(root).free)


def run(api, args, inputs, work, env, oracle, cp):
    assert api.rid() == 'linux-x64' and 'RYUPY_STAGE_TRACE' not in env
    dest = args.stream_report.resolve()
    assert not dest.exists() and not dest.is_relative_to(api.ROOT) and not dest.is_relative_to(work)
    first(api, cp, work, env, 'oracle', 'marker', oracle, None)
    source = api.ROOT / 'runtime/RyuPy.OneFile'
    helper = work / 'helper'
    helper.mkdir()
    for name in ('Streams.cs', 'Streams.csproj'):
        shutil.copy2(Path(__file__).with_name(name), helper)
    shutil.copy2(source / 'DecodedPayloadStream.cs', helper)
    dotnet(helper, 'publish', 'Streams.csproj', '-c', 'Release', '-r', 'linux-x64',
           '--self-contained', 'true', '-o', 'publish')
    command = [helper / 'publish/Streams']
    encoder = tool(source, work / 'encode')
    report = dict(schema=1, revision=os.getenv('GITHUB_SHA'), seed=SEED, wheels=api.PINS,
                  arms=dict(A='serial', B='prefetch', C='chunked', D='chunked-2'),
                  controls=controls(command, encoder, work / 'controls'), builds={})
    cli = args.ryupy.resolve(strict=True)
    frozen = work / 'cli-control'
    shutil.copyfile(cli, frozen)
    data = work / 'streams'
    data.mkdir()
    reference = work / 'dir' / '搬迁 产品 standalone' / 'internal'
    apps = {}
    for name, mode in [('dir', 'standalone'), ('stock', 'onefile')]:
        root = work / name
        root.mkdir()
        def observe(files, dist, moved, metadata, stats, ns):
            build = audit(files, dist, moved, metadata, stats, ns, reference, False)
            report['builds'][name] = build
            if mode == 'onefile':
                archive = mirror(dist, data / 'payload.raw')
                assert archive['file_bytes'] == build['native_dist_bytes']
                archive['q6_encode_ns'] = encode(encoder, data, '6')
                archive['stock_offset'] = unique(moved, data / 'payload.br')
                archive['block_pack_process_ns'] = chunks(command, data)
                report['archive'] = archive
        same(frozen, cli)
        apps[mode] = api.build(cli, inputs, root, mode, env, balanced=mode == 'onefile', observe=observe)
        same(frozen, cli)
    shutil.rmtree(inputs)
    for name, mode in [('dir', 'standalone'), ('stock', 'onefile')]:
        api.verify([apps[mode]], work / name, env, mode, oracle)
    report['host'] = host(data)
    report.update(measure(command, data))
    with dest.open('x', encoding='utf-8') as out:
        json.dump(report, out, indent=2, sort_keys=True)
