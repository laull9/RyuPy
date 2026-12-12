"""独立发行、坏记录与链接反证：静态收集不执行 .pth，不扩大其它钩子权限。"""
import base64
import hashlib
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


class SiteHook(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.site = self.root / ('Lib/site-packages' if sys.platform == 'win32' else
                                 f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages')
        shutil.copytree(Path(packaging.__file__).parent, self.site / 'packaging')
        self.entry = self.root / 'app.py'
        self.entry.write_text('import harbor\n')
        self.hook = self.site / 'init-console.pth'
        self.hook.write_bytes(b'import pathlib; pathlib.Path("unexpected").touch()\n')
        sha = hashlib.sha256(self.hook.read_bytes())
        self.sha = sha.hexdigest()
        self.spec = 'port-tools==1.0:init-console.pth:' + self.sha
        encoded = base64.urlsafe_b64encode(sha.digest()).decode().rstrip('=')
        self.record = f'init-console.pth,sha256={encoded},{self.hook.stat().st_size}\n'
        self.owner('port-tools', 'harbor')
        self.owner('other', 'ship')

    def owner(self, name, module):
        info = self.site / (name.replace('-', '_') + '-1.0.dist-info')
        info.mkdir(exist_ok=True)
        (info / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\nLicense: MIT\n')
        (info / 'WHEEL').write_text('Wheel-Version: 1.0\nTag: py3-none-any\n')
        (self.site / (module + '.py')).write_text('raise RuntimeError()\n')
        entries = [module + '.py'] + [info.name + '/' + n for n in ('WHEEL', 'RECORD', 'METADATA')]
        (info / 'RECORD').write_text(''.join(f'{f},,\n' for f in entries) + self.record)

    def collect(self, spec, error=None):
        request = dict(entry=str(self.entry), environment=str(self.root), requirements=[], dynamic_modules=[],
                       stdlib=[], provided_modules=[], exclude_site_hook=spec)
        result = subprocess.run([sys.executable, '-IBS', '-X', 'utf8', SCRIPT], cwd=self.root,
                                input=json.dumps(request).encode(), capture_output=True, timeout=30)
        self.assertFalse((self.root / 'unexpected').exists())
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error.encode(), result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        report = output['report']
        self.assertEqual(report['excluded_site_hook'], dict(name='port-tools', version='1.0',
                                                            file='init-console.pth', sha256=self.sha))
        files = report['distributions'][0]['files']
        self.assertIn('harbor.py', files)
        self.assertNotIn('init-console.pth', files)
        self.assertEqual(set(files), {row['destination'] for row in output['payloads']})

    def test_ambiguous_owner_even_if_unselected(self):
        row = self.record
        for alias in ('init-console.pth', './init-console.pth', 'INIT-CONSOLE.pth', 'a/../init-console.pth',
                      '../site-packages/init-console.pth', 'a\\..\\init-console.pth'):
            self.record = row.replace('init-console.pth', alias)
            self.owner('other', 'ship')
            self.collect(self.spec, 'RECORD归属不唯一')

    def test_hardlink_and_oversize(self):
        self.unique()
        alias = self.site / 'duplicate'
        os.link(self.hook, alias)
        self.collect(self.spec, '不允许硬链接')
        alias.unlink()
        self.hook.write_bytes(b' ' * (1024 * 1024 + 1))
        self.collect(self.spec, '最多1MiB')

    def unique(self):
        self.record = ''
        self.owner('other', 'ship')

    def test_explicit_exclusion_only(self):
        self.unique()
        self.collect(None, '依赖site启动钩子')
        self.collect(self.spec)
        self.collect(self.spec.replace('1.0:', '1.1:'), '未选中或版本不符')
        self.collect(self.spec.replace('port-tools', 'other'), '未选中或版本不符')
        for bad in ('../foo.pth', 'dir/foo.pth', 'init.egg-link', 'x.pth:other'):
            self.collect(self.spec.replace('init-console.pth', bad), '单一文件名')
        self.collect(self.spec.replace('init-console.pth', 'renamed.pth'), '原位普通文件')
        self.collect(self.spec[:-1], '小写SHA256')
        self.hook.write_bytes(self.hook.read_bytes()[:-1] + b' ')
        self.collect(self.spec, '摘要不符')

    def test_other_hooks_and_bad_record(self):
        row = self.record
        self.unique()
        for other in ('second.pth', 'unknown.egg-link'):
            self.record = row + other + ',,\n'
            self.owner('port-tools', 'harbor')
            self.collect(self.spec, '依赖site启动钩子')
        for invalid in (row + row, row.replace('sha256=', 'sha256=A'), './' + row, '', 'init-console.pth,,\n'):
            self.record = invalid
            self.owner('port-tools', 'harbor')
            self.collect(self.spec, 'RECORD归属不唯一')

    @unittest.skipIf(sys.platform == 'win32', '创建符号链接可能需要额外权限')
    def test_missing_or_link(self):
        self.unique()
        dest = self.hook.rename(self.site / 'alias')
        self.collect(self.spec, '原位普通文件')
        self.hook.symlink_to(dest)
        self.collect(self.spec, '原位普通文件')


if __name__ == '__main__':
    unittest.main()
