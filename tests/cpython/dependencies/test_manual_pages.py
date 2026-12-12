"""直接驱动静态收集器：只允许安装方案中有据可查的独立 man 手册，不放宽 share 边界。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import packaging

SCRIPT = Path(__file__).resolve().parents[3] / 'crates/ryupy-driver/src/cpython_dependencies.py'


class ManualPages(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ryupy-wheel-man-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.venv = self.root / 'env'
        self.site = self.venv / ('Lib/site-packages' if os.name == 'nt'
                                 else f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages')
        self.prefix = '../' * len(self.site.relative_to(self.venv).parts)
        shutil.copytree(Path(packaging.__file__).parent, self.site / 'packaging')
        self.info = self.site / 'harbor_tools-1.0.dist-info'
        self.info.mkdir()
        (self.info / 'METADATA').write_text('Metadata-Version: 2.1\nName: harbor-tools\nVersion: 1.0\nLicense: MIT\n')
        (self.info / 'WHEEL').write_text('Wheel-Version: 1.0\nTag: py3-none-any\n')
        (self.site / 'harbor.py').write_text('raise AssertionError("collector imported app")\n')
        self.entry = self.root / 'app.py'
        self.entry.write_text('import harbor\n')

    def collect(self, relative, *, error=None):
        logical = self.prefix + relative
        entries = ['harbor.py'] + [self.info.name + '/' + name for name in ('METADATA', 'WHEEL', 'RECORD')]
        (self.info / 'RECORD').write_text(''.join(item + ',,\n' for item in [*entries, logical]))
        request = dict(environment=str(self.venv), entry=str(self.entry), requirements=[],
                       dynamic_modules=[], stdlib=[], provided_modules=[])
        result = subprocess.run([sys.executable, '-I', '-S', '-B', '-X', 'utf8', SCRIPT],
                                input=json.dumps(request).encode(), capture_output=True, timeout=30)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error.encode(), result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        result = json.loads(result.stdout)
        row, = result['report']['distributions']
        self.assertEqual(row['manual_pages'], [logical])
        self.assertEqual(set(row['files']), set(entries))
        self.assertEqual({item['destination'] for item in result['payloads']}, set(entries))

    def test_manual_sections_not_runtime_files(self):
        for path in ('share/man/man1/port-info.1', 'share/man/man5/harbor.conf.5'):
            page = self.venv / path
            page.parent.mkdir(parents=True)
            page.write_text('manual')
            self.collect(path)

    def test_unsupported_scheme_and_broken_records(self):
        for path in ('share/bin/task.1', '../share/man/man1/task.1'):
            self.collect(path, error='RECORD路径越界')
        for path in ('man1/task.2', 'man1/../task.1', 'man1/sub/task.1', 'man1/task.py'):
            self.collect('share/man/' + path, error='RECORD手册路径越界')
        self.collect('share/man/man1/absent.1', error='RECORD手册缺失')
        (self.venv / 'share/man/man3/folder.3').mkdir(parents=True)
        self.collect('share/man/man3/folder.3', error='RECORD手册不是原位普通文件')

    @unittest.skipIf(os.name == 'nt', '普通 Windows 用户不一定有创建链接的权限')
    def test_symlinked_file_or_parent_rejected(self):
        root = self.venv / 'share/man'
        (root / 'man1').mkdir(parents=True)
        (self.root / 'tool.1').write_text('outside')
        (root / 'man1/tool.1').symlink_to(self.root / 'tool.1')
        self.collect('share/man/man1/tool.1', error='RECORD手册不是原位普通文件')
        (self.root / 'status.8').write_text('outside')
        (root / 'man8').symlink_to(self.root, target_is_directory=True)
        self.collect('share/man/man8/status.8', error='RECORD手册不是原位普通文件')


if __name__ == '__main__':
    unittest.main()
