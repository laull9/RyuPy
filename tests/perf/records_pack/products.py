"""冻结原件、私有 KIT 和同一 ELF 的两个符号布局；只复制本轮临时构建输出。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(ROOT / 'tests'), str(ROOT / 'tests/general_projects')]
from benchlib.artifact import image_header
from cpython.support import check_generated_entry
from onnx_cpu.brotli.pack import negatives, publish, tool
from onnx_cpu.report_pair import inventory, MANIFEST, same
from onnx_cpu.stages.pack import dotnet, parser, unique
from onnx_cpu.symbols.archive import inspect, tamper
from onnx_cpu.symbols.proof import crc_check, debuglink, elf
from records_profile.payload import archive

SOURCE = ROOT / 'tests/benchmarks/records.py'
PIN = '4827c7745ff004a2d21d55c44db13a792d6ecfb986857acf4efc2873ae2b75bd'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify(out, release, reduced):
    kit = release / 'symbols'
    ticket = json.loads((kit / 'pair.json').read_bytes())
    item = ticket['detached']
    info = ticket['elf']
    side = info['debuglink']
    assert release.stat().st_mode & 0o777 == 0o700
    assert ticket['sdk'] == '10.0.403' and re.fullmatch(r'RyuPyAotHost_\d+_\d+_\d+\.dbg', side)
    assert set(inventory(kit)) == {'pair.json','original.json','embedded.json','Program.cs',
                                   'image/records','image/' + side}
    for p in [kit, *kit.rglob('*')]:
        assert p.stat().st_mode & 0o777 == (0o700 if p.is_dir() else 0o600)
    files = inspect(release, 'records', info, ticket)
    tamper(release, ticket)
    dist, = out.glob('.ryupy-symbols-*.build/records.dist')
    host, = (dist.parent / 'records.build').glob('attempt-*/ryupy-aot-0/host')
    project = ET.parse(host / 'Host.csproj')
    assert project.findtext('PropertyGroup/AssemblyName') + '.dbg' == side
    assert project.findtext('PropertyGroup/PublishAot') == 'true'
    assert (host / 'sdk.version').read_text(encoding='utf-8-sig').strip() == ticket['sdk']
    same(host / 'Program.cs', kit / 'Program.cs')
    for folder in (host / 'bin/Release/net10.0/linux-x64/native', host.parent / 'publish'):
        same(folder / side[:-4], files['image'])
        same(folder / side, files['debug'])
    same(dist / 'records', files['image'])
    same(dist / side, files['debug'])
    same(dist / MANIFEST, files['original'])
    build_id, crc = debuglink(dist / 'records', side)
    crc_check(dist / side, crc)
    assert build_id == elf(dist / side)[1] == info['build_id'] and info['crc32'] == f'{crc:08x}'
    for what in ('image', 'debug'):
        lines = subprocess.check_output(['addr2line', '-f', '-e', files[what], info['address']],
                                        text=True, env=dict(PATH='/usr/bin:/bin', DEBUGINFOD_URLS='')).splitlines()
        assert lines[0] == info['symbol'] == side[:-4] + '_Program__Main' and '/Program.cs:1' in lines[1]
    before = json.loads(files['original'].read_bytes())
    assert before['toolchain']['sdk_version'] == ticket['sdk']
    rows = before['artifacts']
    expected = {x['relative_path']: x['size'] for x in rows}
    assert len(expected) == len(rows) and inventory(dist) == {**expected, MANIFEST: files['original'].stat().st_size}
    assert [x['relative_path'] for x in rows if x['role'] == 'native_executable'] == ['records']
    assert item['relative_path'] == side and item['role'] == 'unclassified_sidecar'
    rows.remove(item)
    assert json.loads(files['embedded'].read_bytes()) == before
    # 唯一允许移到套件的文件来自上面的完整证明；其余文件逐字和权限相等。
    shutil.copytree(dist, reduced, ignore=lambda folder, _: [side] if Path(folder) == dist else [])
    (reduced / MANIFEST).write_bytes(files['embedded'].read_bytes())
    assert set(inventory(reduced)) == set(inventory(dist)) - {side}
    for name in inventory(reduced):
        same(reduced / name, files['embedded'] if name == MANIFEST else dist / name)
        assert (dist / name).stat().st_mode == (reduced / name).stat().st_mode
    return dist, dict(kit_bytes=sum(inventory(kit).values()), debug_bytes=item['size'],
                      manifest_delta=files['original'].stat().st_size-files['embedded'].stat().st_size,
                      hashes=ticket['sha256'], build_id=build_id, crc32=info['crc32'],
                      rejected_tampers=5, source_line=1)


def products(cli, work):
    assert digest(SOURCE) == PIN
    src = work / SOURCE.name
    shutil.copy2(SOURCE, src)
    assert digest(src) == PIN
    out = work / '输出 根'
    release = out / 'records.detached'
    t = time.monotonic_ns()
    proc = subprocess.run([cli, src, '--native', '--onefile', '--onefile-symbols', 'detached',
                           '--onefile-compression', 'balanced', '-o', out],
                          check=True, capture_output=True, cwd=work, timeout=1200)
    elapsed = time.monotonic_ns()-t
    anchor = release / 'onefile/records'
    check_generated_entry(proc.stderr, anchor)
    reduced = work / '外置 镜像'
    full, proof = verify(out, release, reduced)
    source = ROOT / 'runtime/RyuPy.OneFile'
    direct = work / '搬迁 D'
    dest = {a: work / ('搬迁 ' + a) / 'records' for a in 'ABEFKD'}
    dest['K'].parent.mkdir()
    shutil.copy2(anchor, dest['K'])
    same(anchor, dest['K'])
    helper = tool(source, work / 'tools')
    report = dict(proof=proof, cli_build_ns=elapsed, sdk='10.0.403', arms={}, parser=parser(work / 'tests', source),
                  negatives=negatives(helper, work / 'controls'))
    assert report['negatives'] == 20
    pack = work / 'pack'
    pack.mkdir()
    for name in ('Pack.csproj', 'Pack.cs'):
        shutil.copy2(source / name, pack)
    dotnet(pack, 'build', 'Pack.csproj', '-c', 'Release')
    for arm in 'ABEF':
        folder = work / ('archive-' + arm)
        folder.mkdir()
        raw, packed = folder / 'payload.raw', folder / 'payload.br'
        data = archive(full if arm in 'AB' else reduced, raw)
        args = ['balanced'] if arm in 'BF' else []
        t = time.monotonic_ns()
        subprocess.run(['dotnet', pack / 'bin/Release/net10.0/Pack.dll', *args],
                       check=True, cwd=folder, timeout=600)
        data.update(pack_process_ns=time.monotonic_ns()-t, quality='balanced' if args else 'Optimal',
                    compressed_sha256=digest(packed), compressed=packed.stat().st_size)
        subprocess.run(['dotnet', helper, 'verify', raw, packed], check=True, cwd=folder, timeout=60)
        data['publish_ns'] = publish(source, folder / 'stock', packed, dest[arm], False)
        data['offset'] = unique(dest[arm], packed)
        if arm == 'F':
            report['anchor_offset'] = unique(dest['K'], packed)
        report['arms'][arm] = data
        shutil.rmtree(folder)
    a, b, e, f = (report['arms'][x] for x in 'ABEF')
    assert a['raw_sha256'] == b['raw_sha256'] and e['raw_sha256'] == f['raw_sha256']
    assert a['file_bytes'] - e['file_bytes'] == proof['debug_bytes'] + proof['manifest_delta']
    assert a['files'] == e['files'] + 1
    report['inner_sha256'] = digest(full / 'records')
    shutil.copytree(full, direct)
    shutil.move(release / 'symbols', work / '独立 留存')
    shutil.rmtree(out)
    shutil.rmtree(reduced)
    src.unlink()
    for p in dest.values():
        assert p.is_file() and not p.is_symlink() and os.access(p, os.X_OK)
        image_header(p, 'linux-x64')
    report['images'] = {a: dict(bytes=p.stat().st_size, sha256=digest(p)) for a, p in dest.items()}
    assert digest(dest['D']) == proof['hashes']['image'] == report['inner_sha256']
    assert digest(dest['K']) == proof['hashes']['onefile']
    return dest, report
