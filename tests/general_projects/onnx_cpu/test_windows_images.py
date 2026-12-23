"""仅回放 Windows 快照规则和管道边界，不以构造路径代替 Windows 原生执行。"""
import io
import json
from pathlib import Path, PureWindowsPath
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1] / 'cpython')]
import windows_images as images

SYSTEM = PureWindowsPath('C:/Windows/System32')
PYTHON = PureWindowsPath('D:/解包 空格/python')
SITE = PYTHON / 'Lib/site-packages'
CRT = PYTHON / 'ryupy_compiled/vc-runtime'


class WindowsImages(unittest.TestCase):
    def setUp(self):
        self.rows = {phase: [str(SYSTEM / 'KERNEL32.DLL')] for phase in images.PHASES}
        self.end = self.rows['before_shutdown']
        self.end.extend(str(SYSTEM / name) for name in images.SYSTEM[1:])
        self.end.extend(str(PYTHON / name) for name in images.PBS)
        self.end.extend(str(CRT / name) for name in images.CRT)
        self.end.extend(str(SITE / path) for path in images.REQUIRED)

    def check(self, oracle=False):
        return images.observed({'windows_module_paths': self.rows}, PYTHON, SITE, SYSTEM, oracle=oracle)

    def test_optional_dll_requires_exact_path_if_loaded(self):
        self.assertEqual(self.check(), [])
        for path in images.OPTIONAL:
            self.end.append(str(SITE / path))
            self.assertEqual(self.check(), [path.name])
            self.end[-1] = str(SYSTEM / path.name)
            with self.assertRaises(AssertionError):
                self.check()
            self.end.pop()

    def test_all_required_paths_and_unique_names(self):
        for index, path in enumerate(self.end):
            del self.end[index]
            with self.assertRaises(AssertionError):
                self.check()
            self.end.insert(index, str(PureWindowsPath('D:/错误目录') / PureWindowsPath(path).name))
            with self.assertRaises(AssertionError):
                self.check()
            self.end[index] = path
            self.end.append(path.upper())
            with self.assertRaises(AssertionError):
                self.check()
            self.end.pop()

    def test_oracle_system_crt_not_packaged(self):
        for name in images.CRT:
            self.end[self.end.index(str(CRT / name))] = str(SYSTEM / name)
        self.assertEqual(self.check(oracle=True), [])
        with self.assertRaises(AssertionError):
            self.check()

    def test_early_system_crt_or_wheel_is_not_positive(self):
        for path in [SYSTEM / name for name in images.CRT] + [SITE / images.EXTENSION]:
            self.rows['before_entry'].append(str(path))
            with self.assertRaises(AssertionError):
                self.check()
            self.rows['before_entry'].pop()

    def test_dumpbin_evidence_requires_direct_edges(self):
        deps = set(images.SYSTEM + images.PBS + images.CRT)

        def dumpbin(command, **kwargs):
            names = [images.BLAS.name] if command[-1].name == images.ARRAY.name else deps
            text = '  Image has the following dependencies:\r\n'
            text += ''.join('    ' + name.upper() + '\r\n' for name in names)
            return SimpleNamespace(returncode=0, stdout=text.encode('ascii'))

        with patch.object(images, 'execute', dumpbin), patch('builtins.print'):
            images.audit_imports(SITE, {})
            deps.add(images.RUNTIME.name)
            with self.assertRaises(AssertionError):
                images.audit_imports(SITE, {})
            deps.remove(images.RUNTIME.name)
            deps.remove('msvcp140_1.dll')
            with self.assertRaises(AssertionError):
                images.audit_imports(SITE, {})

    def test_unicode_pipe_and_unterminated_data(self):
        msg = json.dumps('搬迁 空格').encode('ascii')
        self.assertEqual(images.handshake(io.BytesIO(msg + b'\r\n')), Path('搬迁 空格'))
        for raw in [b'', msg]:
            with self.assertRaises(AssertionError):
                images.handshake(io.BytesIO(raw))


if __name__ == '__main__':
    unittest.main()
