"""仅限 Linux x64 隔离实验：验证 SDK、发布和迁移后的原始 ELF 对，不按扩展名筛选。"""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
import zlib

from ..report_pair import MANIFEST, inventory, same


def tool(*args, cwd=None):
    p = subprocess.run(args, check=True, cwd=cwd, capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, LC_ALL='C', DEBUGINFOD_URLS=''))
    return p.stdout


def elf(path):
    assert path.is_file() and not path.is_symlink()
    with path.open('rb') as f:
        head = f.read(20)
    assert head[:7] == b'\x7fELF\x02\x01\x01' and struct.unpack('<HH', head[16:]) in ((2, 62), (3, 62))
    table = tool('readelf', '-W', '-S', '-n', path)
    build_id, = re.findall(r'Build ID: ([0-9a-f]{16,128})\b', table)
    return table, build_id


def debuglink(app, name):
    table, identity = elf(app)
    offset, size = re.findall(r'\] \.gnu_debuglink\s+PROGBITS\s+\w+\s+([\da-f]+)\s+([\da-f]+) ', table)[0]
    expected = name.encode('ascii') + b'\0'
    expected += b'\0' * (-len(expected) % 4)
    assert int(size, 16) == len(expected) + 4
    with app.open('rb') as src:
        src.seek(int(offset, 16))
        assert src.read(len(expected)) == expected
        crc, = struct.unpack('<I', src.read(4))
    return identity, crc


def crc_check(path, expected):
    with path.open('rb') as f:
        crc = 0
        while part := f.read(1 << 20):
            crc = zlib.crc32(part, crc)
    if crc != expected:
        raise ValueError('GNU debuglink CRC mismatch')


def identify(dist):
    # 新建构建目录仅一次成功 attempt。SDK 名字来自该次 Host，不从 dist 猜测。
    host, = (dist.parent / 'app.build').glob('attempt-*/ryupy-aot-0/host')
    tree = ET.parse(host / 'Host.csproj')
    assert tree.findtext('PropertyGroup/PublishAot') == 'true'
    name = tree.findtext('PropertyGroup/AssemblyName')
    assert re.fullmatch(r'RyuPyAotHost_[0-9]+_[0-9]+_[0-9]+', name)
    filename = name + '.dbg'
    app, debug = dist / 'app', dist / filename
    manifest = json.loads((dist / MANIFEST).read_bytes())
    assert manifest['toolchain']['sdk_version'] == (host / 'sdk.version').read_text(encoding='utf-8-sig').strip()
    records = manifest['artifacts']
    assert len(records) == len({r['relative_path'] for r in records})
    registered = {r['relative_path']: r['size'] for r in records}
    assert inventory(dist) == {**registered, MANIFEST: (dist / MANIFEST).stat().st_size}
    row, = [r for r in records if r['relative_path'] == filename]
    assert row['role'] == 'unclassified_sidecar' and row['size'] == debug.stat().st_size
    assert [r['relative_path'] for r in records if r['role'] == 'native_executable'] == ['app']
    for root in (host / 'bin/Release/net10.0/linux-x64/native', host.parent / 'publish'):
        same(root / name, app)
        same(root / filename, debug)
    build_id, crc = debuglink(app, filename)
    crc_check(debug, crc)
    table, debug_id = elf(debug)
    assert debug_id == build_id and all(section in table for section in ('.debug_info ', '.debug_line ', '.symtab '))
    return host, manifest, row, dict(build_id=build_id, debuglink=filename, crc32=f'{crc:08x}',
                                     sdk=manifest['toolchain']['sdk_version'], debug_bytes=row['size'])


def remove_record(raw, record):
    # 仅裁掉一条精确记录，其他 UTF8 字节、不相关的 .dbg 和声明全部保留。
    item = json.dumps(record, indent=2, ensure_ascii=False).replace('\n', '\n    ').encode()
    assert raw.count(item) == 1
    pos = raw.index(item)
    end = pos + len(item)
    if raw[end:end + 6] == b',\n    ':
        changed = raw[:pos] + raw[end + 6:]
    else:
        assert raw[pos - 6:pos] == b',\n    '
        changed = raw[:pos - 6] + raw[end:]
    expected = json.loads(raw)
    expected['artifacts'].remove(record)
    assert json.loads(changed) == expected
    return changed


def detach(dist, reduced, export):
    host, manifest, record, proof = identify(dist)
    name = record['relative_path']
    export.mkdir(mode=0o700)
    for filename in ('app', name, MANIFEST):
        shutil.copy2(dist / filename, export)
        same(dist / filename, export / filename)
    shutil.copy2(host / 'Program.cs', export)
    raw = (export / MANIFEST).read_bytes()
    shutil.copytree(dist, reduced, ignore=lambda root, names: [name] if Path(root) == dist else [])
    (reduced / MANIFEST).write_bytes(remove_record(raw, record))
    expected = inventory(dist)
    del expected[name]
    expected[MANIFEST] = (reduced / MANIFEST).stat().st_size
    assert inventory(reduced) == expected
    for filename in expected.keys() - {MANIFEST}:
        same(dist / filename, reduced / filename)
        assert (dist / filename).stat().st_mode == (reduced / filename).stat().st_mode
    # 负例：同名、同大小、原 ELF 头和 build-id 仍在，末字节变动必须被拒绝。
    bad = export / 'negative'
    shutil.copyfile(export / name, bad)
    with bad.open('r+b') as f:
        f.seek(-1, 2)
        v = f.read(1)[0]
        f.seek(-1, 2)
        f.write(bytes([v ^ 1]))
    try:
        crc_check(bad, int(proof['crc32'], 16))
    except ValueError:
        proof['bad_crc_rejected'] = True
    else:
        raise AssertionError('corrupt symbols accepted')
    bad.unlink()
    proof.update(unchanged_files=len(expected) - 1, original_manifest=len(raw),
                 reduced_manifest=expected[MANIFEST], removed=record)
    return proof


def symbolize(export, reduced, proof):
    # 没有同目录符号时不假装能自动恢复；显式对导出的原配入口做离线解析。
    name = proof['debuglink']
    symbol = name[:-4] + '_Program__Main'
    output = tool('nm', '--defined-only', export / name)
    addr, = re.findall(r'^([0-9a-f]+) [tT] ' + re.escape(symbol) + r'$', output, re.M)
    direct = tool('addr2line', '-f', '-e', export / name, addr).splitlines()
    linked = tool('addr2line', '-f', '-e', export / 'app', addr).splitlines()
    assert linked == direct and direct[0] == symbol and '/Program.cs:1' in direct[1], direct[:1]
    assert not (reduced / name).exists()
    proof.update(symbol=symbol, address=addr, source='Program.cs:1')
    (export / 'pair.json').write_text(json.dumps(proof, indent=2))
