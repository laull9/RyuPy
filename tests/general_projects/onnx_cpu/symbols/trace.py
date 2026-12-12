"""Linux q6 实验：同一个内层 ELF 及运行树，仅在独立镜像外置已证明身份的 SDK 符号。"""
import contextlib
import ctypes
import json
import os
from pathlib import Path
import select
import shutil
import struct
import subprocess
import time

from ..brotli.pack import publish
from ..prefetch.experiment import encode, measured, tools
from ..report_pair import audit, CONFIG, MANIFEST, first, orders, same, SEED, summarize
from ..stages.pack import mirror, unique
from .proof import detach, symbolize


@contextlib.contextmanager
def watch(path):
    """Linux 仅监测已存在的这个文件的打开与读取，不把 unlink 或取消监测当成读取。"""
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    assert fd >= 0
    def events():
        flags = 0
        while True:
            try:
                buf = os.read(fd, 65536)
            except BlockingIOError:
                return flags
            i = 0
            while i < len(buf):
                _, mask, _, n = struct.unpack_from('iIII', buf, i)
                assert not mask & 0x4000, 'inotify overflow'
                flags |= mask
                i += 16 + n
    try:
        assert libc.inotify_add_watch(fd, os.fsencode(path), 0x21) >= 0
        with path.open('rb') as f:
            assert f.read(1) == b'\x7f'
        assert events() & 0x21 == 0x21  # 独立正对照：IN_OPEN | IN_ACCESS
        yield
        assert not events() & 0x21, '推理期间读取了独立符号'
    finally:
        os.close(fd)


def file_access(api, exe, work, env, name, oracle):
    cwd, temp, child = api.launch(work, env, 'onefile', 'symbol-watch')
    command = [exe, 'pause', '8']
    with subprocess.Popen(command, cwd=cwd, env=child, stdin=subprocess.PIPE, bufsize=0,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        try:
            assert select.select([p.stdout], [], [], 90)[0]
            model = Path(p.stdout.readline().decode().strip())
            assert model.is_relative_to(temp) and model.name == api.MODEL
            debug = model.parents[2] / name
            assert debug.resolve(strict=True) == debug and debug.is_relative_to(temp)
            with watch(debug):
                out, err = p.communicate(input=b'\n', timeout=90)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)
    api.validate_inference(subprocess.CompletedProcess(command, p.returncode, out, err),
                           cwd, temp, [exe], work, 'onefile', 'pause', oracle)
    assert not any(temp.iterdir())
    return 'positive control; no debug open/access after pre-import pause through exit'


def package(source, tree, folder, exe, original):
    folder.mkdir()
    stats = mirror(tree, folder / 'payload.raw')
    for name in ('Pack.cs', 'Pack.csproj'):
        shutil.copy2(source / name, folder)
    started = time.monotonic_ns()
    encode(folder)
    stats['diagnostic_repack_ns'] = time.monotonic_ns() - started
    packed = folder / 'payload.br'
    if not original:
        publish(source, folder / 'launcher', packed, exe, False)
    stats.update(offset=unique(exe, packed), compressed=packed.stat().st_size,
                 outer_bytes=exe.stat().st_size)
    shutil.rmtree(folder)
    return stats


def check_kit(dist, reduced, export, proof, moved):
    """生产 CLI 导出的套件必须与独立 ELF / SDK / 清单证据逐字相符。"""
    release = dist.parent.parent / 'app.detached'
    assert release.stat().st_mode & 0o777 == 0o700
    kit = release / 'symbols'
    assert sorted(p.name for p in kit.iterdir()) == [
        'Program.cs', 'embedded.json', 'image', 'original.json', 'pair.json']
    record = json.loads((kit / 'pair.json').read_bytes())
    from .archive import inspect
    inspected = inspect(release, 'app', record['elf'], record)
    same(inspected['onefile'], moved)
    assert record == dict(schema=2, sha256=record['sha256'], sdk=proof['sdk'], entry='app', detached=proof['removed'],
                          elf={k: proof[k] for k in ('build_id', 'debuglink', 'crc32', 'symbol', 'address')})
    assert sorted(p.name for p in (kit / 'image').iterdir()) == sorted(['app', proof['debuglink']])
    for name in ('app', proof['debuglink']):
        same(export / name, kit / 'image' / name)
    same(kit / 'original.json', export / MANIFEST)
    same(kit / 'embedded.json', reduced / MANIFEST)
    same(kit / 'Program.cs', export / 'Program.cs')
    return sum(p.stat().st_size for p in kit.rglob('*') if p.is_file())


def run(api, args, inputs, work, env, oracle, cp):
    assert api.rid() == 'linux-x64' and 'RYUPY_STAGE_TRACE' not in env
    production = bool(args.detached_report)
    dest = (args.detached_report or args.symbol_report).resolve()
    assert not dest.is_relative_to(api.ROOT) and not dest.is_relative_to(work) and not dest.exists()
    cli = args.ryupy.resolve(strict=True)
    frozen = work / 'cli-control'
    shutil.copyfile(cli, frozen)
    source = api.ROOT / 'runtime/RyuPy.OneFile'
    first(api, cp, work, env, 'oracle', 'marker', oracle, None)
    report = dict(schema=1, revision=os.getenv('GITHUB_SHA'), seed=SEED, wheels=api.PINS,
                  arms={'A': 'CLI balanced q6', 'B': 'private balanced q6, SDK debug pair exported separately'},
                  clock='warm pages; fresh process; first session.run and exit; full CPU; max single-process KiB',
                  tools=tools(cli), builds={}, archive={})
    ref = work / 'D' / '搬迁 产品 standalone' / 'internal'
    primary, replay = ('B', 'A') if production else ('A', 'B')
    if production:
        report['arms'] = dict(A='q6 同构建完整树重封', B='CLI --onefile-symbols detached q6')
    (work / replay).mkdir()
    exe = {replay: work / replay / '搬迁 产品 onefile' / 'app'}
    export = work / 'private-symbols'
    for arm, mode in [('D', 'standalone'), (primary, 'onefile')]:
        root = work / arm
        root.mkdir()

        def observe(data, dist, moved, metadata, stats, ns):
            build = audit(data, dist, moved, metadata, stats, ns, ref, False)
            report['builds'][arm] = build
            if mode != 'onefile':
                return
            assert data == dist
            reduced = work / 'reduced'
            proof = detach(dist, reduced, export)
            symbolize(export, reduced, proof)
            report['detached'] = proof
            if production:
                report['kit_bytes'] = check_kit(dist, reduced, export, proof, moved)
            a = package(source, dist, work / 'mirror-A', exe['A'] if production else moved, not production)
            b = package(source, reduced, work / 'mirror-B', moved if production else exe['B'], production)
            assert a['file_bytes'] == build['native_dist_bytes']
            assert (b if production else a)['outer_bytes'] == build['outer_file_bytes']
            assert a['files'] == b['files'] + 1
            assert a['file_bytes'] - b['file_bytes'] == (
                proof['debug_bytes'] + proof['original_manifest'] - proof['reduced_manifest'])
            api.image_header(exe[replay], api.rid())
            report['archive'].update(A=a, B=b)
            print('SDK identity and detached archive', proof, a, b, flush=True)
            shutil.rmtree(reduced)

        same(frozen, cli)
        exe[arm] = api.build(cli, inputs, root, mode, env, observe=observe, balanced=mode == 'onefile',
                             detached=production and mode == 'onefile')
        same(frozen, cli)
    shutil.rmtree(inputs)
    config = json.loads((ref / CONFIG).read_bytes())
    for a in 'DAB':
        api.verify([exe[a]], work / a, env, 'standalone' if a == 'D' else 'onefile', oracle)
    rows = []
    with api.readonly(exe['A'].parent), api.readonly(exe['B'].parent):
        report['watch'] = file_access(api, exe['A'], work / 'A', env, report['detached']['debuglink'], oracle)
        if production:
            from .debug_root import probe
            report['gdb_file_only'] = probe(api, exe['B'], work / 'B', env, oracle, export, ref,
                                            report['detached'])
        for i, order in enumerate(['AB', 'BA', *orders(SEED)]):
            row = {'order': order}
            for a in order:
                row[a] = measured(api, [exe[a]], work / a, env, 'onefile', f'trial-{i:02d}', oracle, config)
            if i >= 2:
                rows.append(row)
    report['rows'] = rows
    report['paired'] = {k: summarize(rows, k) for k in ('first_ns', 'exit_ns', 'cpu_us', 'maxrss_kib')}
    print('ORT paired', report['paired'], flush=True)
    with dest.open('x', encoding='utf-8') as out:
        json.dump(report, out, indent=2, sort_keys=True, ensure_ascii=False)
