"""同一发布 CLI、同一套输入的 ORT 配对。只变审计报告排版；不以推理吞吐解释首响应。"""
import json
import os
from pathlib import Path
import random
import select
import shutil
from statistics import median
import subprocess
import time
from urllib.parse import unquote


PAIRS = 20
SEED = 49014801758
REPORT = 'cpython-provider.json'
CONFIG = 'ryupy-cpython.json'
MANIFEST = 'ryupy-artifact.json'


def same(a, b):
    """所有运行载荷逐字比较；不把文件名、长度或未启用的清单摘要当等价证明。"""
    assert a.is_file() and b.is_file() and not a.is_symlink() and not b.is_symlink()
    assert a.stat().st_size == b.stat().st_size, a.name
    with a.open('rb') as x, b.open('rb') as y:
        while True:
            block = x.read(1024 * 1024)
            assert block == y.read(1024 * 1024), a.name
            if not block:
                break


def inventory(root):
    files = {}
    for p in root.rglob('*'):
        assert not p.is_symlink(), p
        if not p.is_dir():
            assert p.is_file(), p
            files[p.relative_to(root).as_posix()] = p.stat().st_size
    return files


def runtime_files(data):
    # 每次独立链接的入口、调试映像和记录其尺寸的外层清单另计，不能据此声称整包二进制相同。
    return {name: n for name, n in inventory(data).items()
            if name not in (REPORT, MANIFEST, '.ryupy-layout.json', 'app')
            and not ('/' not in name and name.endswith('.dbg'))}


def canonical(report):
    # 严格区分 true/1、整数/浮点、字符串字面空白和数组顺序。
    return json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                      allow_nan=False).encode()


def compare(reference, data, report):
    prior = json.loads((reference / REPORT).read_bytes())
    assert canonical(prior) == canonical(report), '审计 JSON 不等价'
    payload = runtime_files(data)
    assert payload == runtime_files(reference), '运行文件集合或大小变化'
    assert CONFIG in payload and 'libryupy_cpython.so' in payload
    for name in payload:
        same(reference / name, data / name)
    return len(payload)


def audit(data, root, moved, report, stats, build_ns, reference, compact):
    assert report['schema'] == report['interface_catalog']['schema'] == 1
    config = json.loads((data / CONFIG).read_bytes())
    assert config['schema'] == 1 and config['python_version'] == report['python_version']
    assert config['shim'] == 'libryupy_cpython.so' and (data / config['library']).is_file()
    source = report['distribution_source']
    assert source['project'] == 'python-build-standalone'
    assert report['archive_url'] == source['install_archive']
    for key in ('install_archive', 'metadata_archive'):
        assert '/20260211/cpython-3.11.14+20260211-x86_64-unknown-linux-gnu' in unquote(source[key])
    public = inventory(root)
    manifest = json.loads((data / MANIFEST).read_bytes())
    assert manifest['toolchain']['sdk_version'] == '10.0.403', manifest['toolchain']
    listed = {a['relative_path']: a['size'] for a in manifest['artifacts']}
    assert len(listed) == len(manifest['artifacts'])
    assert listed == {k: v for k, v in public.items() if k != (data / MANIFEST).relative_to(root).as_posix()}
    declared = {f['path']: f['bytes'] for f in report['files']}
    assert len(declared) == len(report['files'])
    assert declared == {'python/' + k: n for k, n in inventory(data / 'python').items()}
    checked = compare(reference, data, report)
    if compact:
        assert stats['provider_report_bytes'] < (reference / REPORT).stat().st_size
    else:
        same(reference / REPORT, data / REPORT)
    onefile = data == root
    return dict(stats, build_ns=build_ns, provider_runtime_files_equal=checked,
                sdk=manifest['toolchain']['sdk_version'], archives={k: source[k] for k in ('install_archive', 'metadata_archive')},
                native_entry_bytes=public['app'], manifest_bytes=(data / MANIFEST).stat().st_size,
                native_dist_bytes=sum(public.values()), published_bytes=(
                    moved.stat().st_size if onefile else sum(inventory(moved.parent).values())),
                outer_file_bytes=moved.stat().st_size if onefile else None)


def first(api, command, work, env, mode, tag, oracle, config, *, stamps=None):
    """在第一组 session.run 后立刻冲刷标记；计到父进程收到标记，另计退出和解包清理。"""
    cwd, temp, child = api.launch(work, env, mode, tag)
    argv = [*command, 'first', '8']
    started = time.perf_counter_ns()
    with subprocess.Popen(argv, cwd=cwd, env=child, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, bufsize=0) as p:
        try:
            pending = b''
            deadline = time.monotonic() + 90
            while b'\n' not in pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([p.stdout], [], [], remaining)[0]:
                    raise TimeoutError('未收到首组 ORT 返回标记')
                block = os.read(p.stdout.fileno(), 4096)
                if not block:
                    break
                pending += block
                assert len(pending) <= 8192
            arrived = time.perf_counter_ns()
            out, err = p.communicate(timeout=90)
            ended = time.perf_counter_ns()
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)
    marker, _, rest = pending.partition(b'\n')
    assert marker == b'FIRST_RESULT', (marker[:60], p.returncode, err[:500])
    result = subprocess.CompletedProcess(argv, p.returncode, rest + out, err)
    api.validate_inference(result, cwd, temp, command, work, mode, 'first', oracle)
    if mode == 'onefile':
        assert not any(temp.iterdir())
    if mode != 'oracle':
        host = json.loads((cwd / 'host.json').read_bytes())
        root = Path(host['shim_library']).parent
        assert Path(host['shim_library']) == root / config['shim']
        assert Path(host['python_library']) == root / config['library']
    if stamps is not None:
        stamps.extend((started, arrived, ended))
    return {'first_ns': arrived - started, 'exit_ns': ended - started}


def orders(seed, pairs=PAIRS):
    assert pairs >= 4 and not pairs % 2
    order = ['AB', 'BA'] * (pairs // 2)
    random.Random(seed).shuffle(order)
    return order


def summarize(rows, metric):
    def spread(values):
        m = median(values)
        return {'median': m, 'mad': median(abs(x - m) for x in values),
                'min': min(values), 'max': max(values)}
    ratios = [r['B'][metric] / r['A'][metric] for r in rows]
    rng = random.Random(SEED)
    boot = sorted(median(rng.choices(ratios, k=len(rows))) for _ in range(5000))
    return {'arms': {a: spread([r[a][metric] for r in rows]) for a in 'AB'},
            'B_over_A': spread(ratios), 'faster_pairs': sum(x < 1 for x in ratios),
            'bootstrap_median_95': [boot[124], boot[4874]],
            'by_order': {o: spread([x for x, row in zip(ratios, rows) if row['order'] == o])
                         for o in ('AB', 'BA')}}


def paired(api, args, inputs, work, env, oracle, cp):
    assert api.rid() == 'linux-x64'
    dest = args.pair_report.resolve()
    assert not dest.is_relative_to(api.ROOT) and not dest.is_relative_to(work) and not dest.exists()
    cli = args.ryupy.resolve(strict=True)
    frozen = work / 'cli-control'
    shutil.copyfile(cli, frozen)
    first(api, cp, work, env, 'oracle', 'marker', oracle, None)
    evidence = {'schema': 1, 'seed': SEED, 'pairs': PAIRS, 'version': api.VERSION,
                'wheels': api.PINS, 'revision': os.getenv('GITHUB_SHA'), 'runs': {},
                'arms': {'A': 'default', 'B': '--compact-provider-report'},
                'clock': 'spawn-to-first-session.run-return-IPC; warm-cache fresh process'}
    products = {}
    reference = work / 'A' / '搬迁 产品 standalone' / 'internal'
    # A/目录必须先建：搬迁后的只读副本成为四次构建共同对照；单文件调换构建顺序。
    for mode, order in [('standalone', 'AB'), ('onefile', 'BA')]:
        record = evidence['runs'][mode] = {'build_order': order, 'build': {}}
        for arm in order:
            sandbox = work / arm
            sandbox.mkdir(exist_ok=True)
            same(frozen, cli)
            def observe(data, dist, moved, report, stats, build_ns):
                record['build'][arm] = audit(data, dist, moved, report, stats,
                                             build_ns, reference, arm == 'B')
            products[mode, arm] = api.build(cli, inputs, sandbox, mode, env,
                                             compact=arm == 'B', observe=observe)
            same(frozen, cli)
        print(mode, '构建与体积（单次，非速度结论）', record['build'], flush=True)
    shutil.rmtree(inputs)
    config = json.loads((reference / CONFIG).read_bytes())
    for (mode, arm), exe in products.items():
        api.verify([exe], work / arm, env, mode, oracle)
    for idx, (mode, record) in enumerate(evidence['runs'].items()):
        with api.readonly(products[mode, 'A'].parent), api.readonly(products[mode, 'B'].parent):
            rows = []
            for i, order in enumerate(['AB', 'BA'] + orders(SEED + idx)):
                row = {'order': order}
                for arm in order:
                    row[arm] = first(api, [products[mode, arm]], work / arm, env, mode,
                                     f'first-{i:03d}', oracle, config)
                if i >= 2:
                    rows.append(row)
            record['pairs'] = rows
            record['summary'] = {key: summarize(rows, key) for key in ('first_ns', 'exit_ns')}
            print(mode, '热缓存新进程配对（纳秒）', record['summary'], flush=True)
    with dest.open('x', encoding='utf-8') as out:
        json.dump(evidence, out, sort_keys=True, ensure_ascii=False, indent=2)
