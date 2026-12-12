"""独立套件的验收器。可信期望值来自刚发布且单独保留的 pair，不从被改档案重建。"""
import hashlib
from pathlib import Path
import re
import subprocess


def inspect(release, name, info, trusted):
    kit = release / 'symbols'
    assert trusted['schema'] == 2 and trusted['entry'] == name and trusted['elf'] == info
    files = {'onefile': release / 'onefile' / name, 'image': kit / 'image' / name,
             'debug': kit / 'image' / info['debuglink'], 'original': kit / 'original.json',
             'embedded': kit / 'embedded.json'}
    assert set(trusted['sha256']) == files.keys()
    for key, p in files.items():
        if p.is_symlink() or not p.is_file():
            raise ValueError(key)
        with p.open('rb') as src:
            if hashlib.file_digest(src, 'sha256').hexdigest() != trusted['sha256'][key]:
                raise ValueError(key)
    return files


def identity(path):
    notes = subprocess.run(['readelf', '-nW', path], capture_output=True, text=True,
                           check=True, timeout=30, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
    value, = re.findall(r'Build ID: ([0-9a-f]{16,128})\b', notes.stdout)
    return value


def tamper(release, trusted):
    # 只对本轮独占测试目录中尚未分发的档案逐字恢复；不写 pair。
    name, info = trusted['entry'], trusted['elf']
    files = inspect(release, name, info, trusted)
    for key in ('image', 'debug', 'onefile', 'original', 'embedded'):
        path = files[key]
        if key in ('image', 'debug', 'onefile'):
            before = identity(path)
            if key != 'onefile':
                assert before == info['build_id']
        with path.open('r+b') as dst:
            dst.seek(-1, 2)
            original = dst.read(1)
            try:
                dst.seek(-1, 2)
                dst.write(bytes([original[0] ^ 1]))
                dst.flush()
                if key in ('image', 'debug', 'onefile'):
                    assert before == identity(path), key
                try:
                    inspect(release, name, info, trusted)
                except ValueError as e:
                    assert e.args == (key,)
                else:
                    raise AssertionError(key)
            finally:
                dst.seek(-1, 2)
                dst.write(original)
        inspect(release, name, info, trusted)
    print('完整档案尾字节损坏已拒绝：3 个同 Build ID ELF、2 份清单')
