"""GNU 分离调试文件正例、绑定错误和同名可加载 ELF 负例；只构建，不执行被测文件。"""
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alias_probe as probe


@unittest.skipUnless(sys.platform == 'linux', 'Linux ELF 审计')
class DebugSidecar(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exe = self.root / 'app'
        self.dbg = self.root / 'internal/RyuPyAotHost_1_123456_0.dbg'
        self.dbg.parent.mkdir()
        self.compile(self.exe, '-pie', '-fPIE')
        self.command('objcopy', '--only-keep-debug', self.exe, self.dbg)
        self.link()

    def command(self, *args, **kwargs):
        subprocess.run(args, cwd=self.root, check=True, **kwargs)

    def compile(self, dest, *options):
        self.command('cc', '-g', '-Wl,--build-id', '-x', 'c', '-', '-x', 'none', *options,
                     '-o', dest, input=b'int main(void) {return 0;}\n')

    def link(self):
        self.command('objcopy', '--remove-section=.gnu_debuglink', self.exe)
        self.command('objcopy', '--add-gnu-debuglink=' + str(self.dbg), self.exe)

    def test_real_split_and_invalid_companions(self):
        probe.verify_debug_companion(self.exe, self.dbg)
        self.assertEqual(probe.dependencies(self.exe, self.dbg), [])
        other = self.dbg.with_name('RyuPyAotHost_1_123457_0.dbg')
        shutil.copyfile(self.dbg, other)
        with self.assertRaises(AssertionError):
            probe.verify_debug_companion(self.exe, other)
        with self.dbg.open('ab') as stream:
            stream.write(b'crc mismatch')
        with self.assertRaises(AssertionError):
            probe.verify_debug_companion(self.exe, self.dbg)

    def test_same_name_and_matching_crc_still_need_same_build(self):
        other = self.root / 'different'
        self.compile(other, '-pie', '-fPIE', '-Wl,--build-id=0x1122334455667788')
        self.command('objcopy', '--only-keep-debug', other, self.dbg)
        self.link()
        with self.assertRaises(AssertionError):
            probe.verify_debug_companion(self.exe, self.dbg)

    def test_forged_link_cannot_hide_code_or_alias(self):
        # 连同主程序的 build-id 一起复制，再重新计算调试链接的 CRC；仍是可执行映像。
        shutil.copyfile(self.exe, self.dbg)
        self.link()
        with self.assertRaises(AssertionError):
            probe.verify_debug_companion(self.exe, self.dbg)
        self.assertIn('libc.so.6', probe.dependencies(self.exe, self.dbg))
        lib = self.root / probe.ALIAS
        self.compile(lib, '-shared', '-fPIC', '-Wl,-soname,' + probe.ALIAS)
        for flags in [('-pie', '-fPIE'), ('-shared', '-fPIC')]:
            self.compile(self.dbg, *flags, '-Wl,--no-as-needed', lib)
            self.link()
            with self.assertRaisesRegex(AssertionError, 'libpython3.13.so'):
                probe.dependencies(self.exe, self.dbg)

    def test_other_diagnostics_still_fail(self):
        response = subprocess.CompletedProcess([], 0, 'There is no dynamic section in this file.',
                                               probe.INTERP_ERROR + 'unexpected warning\n')
        with patch.object(subprocess, 'run', return_value=response), self.assertRaises(AssertionError):
            probe.dependencies(self.exe, self.dbg)


if __name__ == '__main__':
    unittest.main()
