#!/usr/bin/env python3
"""用真实 zstd 与两种 tar 消费顺序验证官方发行归档流。"""
import io
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / 'crates/ryupy-driver/src/cpython_portable.py'
extract_archive = runpy.run_path(str(SOURCE))['extract_archive']


@unittest.skipUnless(os.name == 'posix' and shutil.which('zstd') and shutil.which('tar'),
                     '此回归需要 POSIX、tar 和 zstd')
class PortableArchiveTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = root / 'out'
        self.out.mkdir()
        self.tools = root / 'tools'
        self.tools.mkdir()
        raw = root / 'metadata.tar'
        self.archive = root / 'metadata.tar.zst'
        with tarfile.open(raw, 'w') as archive:
            for name, body in [('python/PYTHON.json', b'{}\n'),
                               ('python/build/payload.dat', b'x' * (8 * 1024 * 1024))]:
                member = tarfile.TarInfo(name)
                member.size = len(body)
                archive.addfile(member, io.BytesIO(body))
        subprocess.run(['zstd', '-q', '--check', str(raw), '-o', str(self.archive)], check=True)

    def early_tar(self):
        # 只模拟 tar 已取完成员就退出的时序；另一个用例核对真实 tar 的提取。
        early = self.tools / 'tar'
        early.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) +
                         " -IBS -c 'import sys; sys.stdin.buffer.read(512)'\n")
        early.chmod(0o700)
        return patch.dict(os.environ, PATH=str(self.tools) + os.pathsep + os.environ['PATH'])

    def test_selective_tar_layout(self):
        extract_archive(self.archive, self.out, ('python/PYTHON.json',))
        self.assertEqual((self.out / 'python/PYTHON.json').read_bytes(), b'{}\n')
        self.assertFalse((self.out / 'python/build').exists())

    def test_decoder_does_not_fail_when_tar_closes_early(self):
        with self.early_tar():
            extract_archive(self.archive, self.out, ('python/PYTHON.json',))

    def test_checksum_failure_after_early_tar_is_not_ignored(self):
        data = bytearray(self.archive.read_bytes())
        data[-1] ^= 1
        self.archive.write_bytes(data)
        with self.early_tar(), self.assertRaisesRegex(ValueError, '退出码'):
            extract_archive(self.archive, self.out, ('python/PYTHON.json',))


if __name__ == '__main__':
    unittest.main()
