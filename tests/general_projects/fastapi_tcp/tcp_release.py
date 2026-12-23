"""Linux x64，真实发布组成测试；镜像只验档位，从不执行重封外壳。"""
import contextlib
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from statistics import median
import tempfile
import time

from onnx_cpu.brotli.pack import encode, tool
from onnx_cpu.report_pair import canonical, inventory, CONFIG, REPORT, MANIFEST, summarize
from onnx_cpu.stages.pack import mirror, unique
from tcp_load import load, check_process, check_db, READS, PLAYERS, stats
from tcp_stages import digest


ROOT = Path(__file__).resolve().parents[3]
STRIP = '--strip-libpython-debug'
COMPACT = '--compact-provider-report'
FLAGS = {'A': [], 'B': [STRIP], 'K': [STRIP, COMPACT],
         'C': [STRIP, COMPACT, '--onefile-compression', 'balanced']}
LIBS = ('python/lib/libpython3.13.so.1.0', 'python/lib/libpython3.13.so')


def fingerprint(data):
    return sha256(canonical(data)).hexdigest()


def signatures(report, sizes, stripped):
    # 已按本臂磁盘文件逐条核对。A 对 B 只归一两个库的长度和新增证据；B/K/C 全字段比较。
    declared = {f['path']: f['bytes'] for f in report['files']}
    assert len(declared) == len(report['files']) and declared == sizes
    assert all(name in declared for name in LIBS)
    assert ('libpython_strip_debug' in report) == stripped
    full = fingerprint(report)
    normalized = dict(report)
    if stripped:
        del normalized['libpython_strip_debug']
    normalized['files'] = [dict(f, bytes=0) if f['path'] in LIBS else f for f in report['files']]
    return full, fingerprint(normalized)


def audit(dist, exe, arm, helper, verify_stripped):
    if arm != 'A':
        verify_stripped(dist, 'onefile')
    report = json.loads((dist / REPORT).read_bytes())
    assert report['execution'] == 'cpython_delegated_entry' and report['rid'] == 'linux-x64'
    assert report['schema'] == report['interface_catalog']['schema'] == 1
    assert report['python_version'] == '3.13.3'
    assert report['build_configuration']['source_build'] == 'python-build-standalone@20250529'
    assert report['archive_url'] == report['distribution_source']['install_archive']
    assert not report['dependency_downloads_at_runtime']
    files = inventory(dist)
    manifest = json.loads((dist / MANIFEST).read_bytes())
    listed = {row['relative_path']: row['size'] for row in manifest['artifacts']}
    assert len(listed) == len(manifest['artifacts'])
    assert listed == {k: v for k, v in files.items() if k != MANIFEST}
    sdk = manifest['toolchain']['sdk_version']
    assert sdk == '10.0.403'
    full, normalized = signatures(report, {k: v for k, v in files.items()
                                           if k.startswith('python/')}, arm != 'A')
    symbols = [k for k in files if '/' not in k and k.endswith('.dbg')]
    assert len(symbols) == 1 and symbols[0].startswith('RyuPyAotHost_')
    runtime = {k: digest(dist / k) for k in files
               if k not in (REPORT, MANIFEST, 'probe', *symbols)}
    assert CONFIG in runtime and 'libryupy_cpython.so' in runtime
    assert runtime[LIBS[0]] == runtime[LIBS[1]]
    # 不信任参数记录：同一个原版 SDK 对本次私有发布树打包、解码核对并在正式产品中唯一定位。
    with tempfile.TemporaryDirectory(dir=dist.parent) as tmp:
        root = Path(tmp)
        archive = mirror(dist, root / 'payload.raw', entry=b'probe')
        assert archive['file_bytes'] == sum(files.values())
        profile = '6' if arm == 'C' else 'Optimal'
        encode(helper, root, profile)
        packed = root / 'payload.br'
        archive.update(profile=profile, offset=unique(exe, packed), compressed=packed.stat().st_size,
                       compressed_sha256=digest(packed))
    return dict(flags=FLAGS[arm], sdk=sdk, archive=archive, outer_bytes=exe.stat().st_size,
                outer_sha256=digest(exe), inner_sha256=digest(dist / 'probe'),
                sdk_debug_bytes=files[symbols[0]], manifest_sha256=digest(dist / MANIFEST),
                report_bytes=files[REPORT], report_sha256=digest(dist / REPORT),
                canonical_sha256=full, normalized_sha256=normalized, runtime_count=len(runtime),
                runtime_sha256=fingerprint(runtime), lib_bytes=files[LIBS[0]],
                nonlib_sha256=fingerprint({k: v for k, v in runtime.items() if k not in LIBS}))


def build_release(args, work, entry, venv, env, options, build, verify_stripped):
    assert 'RYUPY_CPYTHON_STRIP_DEBUG' not in env
    helper = tool(ROOT / 'runtime/RyuPy.OneFile', work / 'encoder')
    cli = digest(args.ryupy)
    builds, products = {}, {}
    for arm, flags in FLAGS.items():
        folder = work if arm == 'A' else work / arm
        folder.mkdir(exist_ok=True)
        opts = copy.copy(args)
        if arm != 'A':
            opts.mode = ['onefile']

        def inspect(dist, exe, elapsed):
            builds[arm] = audit(dist, exe, arm, helper, verify_stripped)
            builds[arm]['build_to_relocation_ns'] = elapsed

        group = build(opts, folder, entry, venv, env, options + flags, False, audit=inspect)
        assert digest(args.ryupy) == cli
        if arm == 'A':
            stock = group
        products[arm] = group['onefile']
    shutil.rmtree(work / 'encoder')
    for key in ('normalized_sha256', 'nonlib_sha256'):
        assert len({b[key] for b in builds.values()}) == 1, key
    for key in ('canonical_sha256', 'runtime_sha256'):
        assert len({builds[a][key] for a in 'BKC'}) == 1, key
    assert builds['B']['lib_bytes'] < builds['A']['lib_bytes']
    assert builds['K']['report_sha256'] == builds['C']['report_sha256']
    assert builds['K']['report_bytes'] < builds['B']['report_bytes']
    return stock, (builds, products)


def reap(process, metrics):
    # PBS 的 os 模块不一定暴露 pidfd_open。只回收本次子进程，不把此前构建峰值计入。
    deadline = time.monotonic() + 30
    while True:
        pid, status, usage = os.wait4(process.pid, os.WNOHANG)
        if pid:
            assert pid == process.pid
            process.returncode = os.waitstatus_to_exitcode(status)
            metrics.update(peak_kib=usage.ru_maxrss, cpu_ms=1000 * (usage.ru_utime + usage.ru_stime))
            return process.returncode
        if time.monotonic() >= deadline:
            raise TimeoutError('等待真实发布进程退出超时')
        time.sleep(0.001)


def orders():
    # 奇数臂 Williams 平衡：每位置各两次，每种有序相邻各两次。
    for i in range(5):
        row = ''.join('PABKC'[(i+j) % 5] for j in (0, 1, 4, 2, 3))
        yield row
        yield row[::-1]


def measure_release(args, work, env, polluted, expected, release, live, verify, copy_entry):
    builds, products = release
    profile = json.loads(args.profile.read_bytes())
    assert profile['products']['onefile'] == builds['A']['outer_sha256']
    assert not profile['strip_debug'] and profile['cli_sha256'] == digest(args.ryupy)
    assert profile['python_sha256'] == digest(args.python)
    contract = dict(P=profile['contract']['oracle'], A=profile['contract']['onefile'])
    log = contract['P']['first']['combined_log_sha256']
    for arm in 'BKC':
        proof = {}
        verify({'onefile': products[arm]}, work / arm, polluted, expected, proof)
        contract[arm] = proof['onefile']
        for key in ('first', 'restart'):
            check_process(contract[arm][key], log)
    assert not (work / 'inputs').exists() and not (work / 'encoder').exists()
    assert not list(work.rglob('build-onefile'))
    rows = []
    for i, order in enumerate(['PABKC', 'CKBAP', *orders()]):
        row = {'order': order}
        for arm in order:
            directory = work / f'release-{i}-{arm}'
            directory.mkdir()
            db, metrics = directory / 'players.db', {}
            with contextlib.ExitStack() as stack:
                if arm == 'P':
                    tmp = stack.enter_context(tempfile.TemporaryDirectory(dir=directory))
                    command = [args.python.absolute(), '-B', copy_entry(Path(tmp) / 'fixture')]
                    mode, child = 'oracle', env
                else:
                    command, mode, child = [products[arm]], 'onefile', polluted
                with live(command, mode, directory / 'run', child, db, [],
                          metrics=metrics, reap=reap) as port:
                    final, read, write = load(port)
            check_db(db, final)
            check_process(metrics, log)
            assert len(read['latency_ns']) == READS and len(write['latency_ns']) == PLAYERS
            row[arm] = dict(metrics, read_rps=stats(read)['rps'], write_rps=stats(write)['rps'])
        if i >= 2:
            rows.append(row)
    for arm, path in products.items():
        assert digest(path) == builds[arm]['outer_sha256']
    fields = ('startup_ms', 'process_ms', 'work_ms', 'stop_ms', 'read_rps', 'write_rps',
              'cpu_ms', 'peak_kib')
    paired = {}
    for a, b in ('PA', 'PB', 'PK', 'PC', 'AB', 'BK', 'KC', 'BC', 'AC'):
        samples = [{'A': r[a], 'B': r[b],
                    'order': 'AB' if r['order'].index(a) < r['order'].index(b) else 'BA'}
                   for r in rows]
        paired[b + '_over_' + a] = {f: summarize(samples, f) for f in fields}
    medians = {a: {f: median(r[a][f] for r in rows) for f in fields} for a in 'PABKC'}
    print('正式 CLI 五臂中位数', medians, flush=True)
    with args.release_report.open('x', encoding='utf-8') as out:
        json.dump(dict(schema=1, scope='Linux x64 CP vs relocated OneFile; delegated entry',
                       profile_sha256=digest(args.profile), warmups_excluded=2, builds=builds,
                       contract=contract, medians=medians, paired=paired, rows=rows), out, indent=2)
