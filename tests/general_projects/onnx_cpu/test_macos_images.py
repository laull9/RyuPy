"""只回放 dyld 路径判定负例；不能用此测试代替 macOS 实机推理。"""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from macos_images import ARRAY, BLAS, EXTENSION, LIBPYTHON, SHARED, observed


class Images(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve() / '解包 临时'
        self.python = self.root / 'python'
        self.site = self.python / 'lib/python3.11/site-packages'
        self.shim = self.root / 'libryupy_cpython.dylib'
        self.paths = [self.shim, self.python / LIBPYTHON, self.site / ARRAY, self.site / BLAS,
                      self.site / EXTENSION, Path('/usr/lib/libSystem.B.dylib')]

    def check(self, paths):
        return observed(list(map(str, paths)), self.site, self.python, self.shim)

    def test_optional_versioned_library_is_not_assumed(self):
        baseline = [LIBPYTHON.as_posix(), BLAS.as_posix()]
        self.assertEqual(self.check(self.paths), sorted(baseline))
        self.assertEqual(self.check(self.paths + [self.site / SHARED]), sorted(baseline + [SHARED.as_posix()]))

    def test_missing_duplicate_alias_or_ambient(self):
        for path in self.paths[:-1]:
            with self.assertRaises(AssertionError):
                self.check([other for other in self.paths if other != path])
        for bad in (self.site / EXTENSION, self.site / SHARED.parent / 'libonnxruntime.dylib',
                    Path('/opt/external') / SHARED, Path('libpython3.11.dylib')):
            with self.assertRaises(AssertionError):
                self.check(self.paths + [bad])


if __name__ == '__main__':
    unittest.main()
