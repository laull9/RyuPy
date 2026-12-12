"""可在非 Windows 主机回放路径判定；这些合成快照不能替代真实 NativeAOT 子进程。"""
from pathlib import Path, PureWindowsPath
import os
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / 'cpython')]
import windows_modules
from windows_modules import CRT, EXT, PHASES, verify, verify_packaged

SYSTEM = PureWindowsPath('C:/Windows/System32')


class WindowsModulePaths(unittest.TestCase):
    def setUp(self):
        self.reset_report()

    def reset_report(self):
        data = PureWindowsPath('D:/搬迁 空格/解包')
        self.crt = data / 'python/ryupy_compiled/vc-runtime' / CRT
        self.ext = data / 'python/Lib/site-packages' / EXT
        self.snapshots = {phase: [str(SYSTEM / 'KERNEL32.DLL')] for phase in PHASES}
        self.end = self.snapshots['before_shutdown']
        self.end.extend((str(self.ext), str(self.crt)))
        self.report = {'windows_module_paths': self.snapshots,
                       'shim_library': str(data / 'ryupy_cpython.dll'),
                       'module_paths': {'_duckdb': str(self.ext)}}

    def test_extracted_directory_need_not_still_exist(self):
        self.end[-1] = '\\\\?\\' + str(self.crt).upper()
        self.assertEqual(verify(self.report, self.crt), 'before_shutdown')
        with patch('builtins.print'):
            verify_packaged(self.report, 'onefile')

    def test_preloaded_system_copy_never_counts_as_packaged(self):
        self.snapshots['before_provider'].append(str(SYSTEM / CRT))
        with self.assertRaisesRegex(AssertionError, 'before_provider'):
            verify(self.report, self.crt)
        self.end[-1] = str(SYSTEM / CRT)
        self.assertEqual(verify(self.report, SYSTEM / CRT), 'before_provider')
        with self.assertRaises(AssertionError):
            verify_packaged(self.report, 'standalone')

    def test_multiple_mappings_rejected_even_with_correct_one(self):
        self.end.append(str(SYSTEM / CRT.upper()))
        with self.assertRaisesRegex(AssertionError, '不唯一'):
            verify(self.report, self.crt)

    def test_missing_capture_or_control_is_not_absence(self):
        for invalid in (None, [], [str(self.crt)]):
            self.snapshots['before_entry'] = invalid
            with self.assertRaises(AssertionError):
                verify(self.report, self.crt)

    def test_extension_path_and_owner_must_agree(self):
        self.end[-2] = str(SYSTEM / EXT)
        with self.assertRaisesRegex(AssertionError, '扩展路径'):
            verify(self.report, self.crt)

    def test_missing_crt_control_requires_both_images_absent(self):
        del self.end[-2:]
        with self.assertRaises(AssertionError):
            verify(self.report, None, loaded=False)
        self.report['module_paths'].clear()
        self.assertEqual(verify(self.report, None, loaded=False), 'absent')
        self.end.append(str(self.ext))
        with self.assertRaises(AssertionError):
            verify(self.report, None, loaded=False)


    def test_directory_control_restores_private_crt_on_success_or_error(self):
        for outcome in ('system', 'missing', 'other'):
            self.reset_report()
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as directory:
                work = Path(directory).resolve()
                db = work / 'db'
                db.write_bytes(b'unchanged')
                exe = work / 'app.exe'
                crt = work / 'internal/python/ryupy_compiled/vc-runtime' / CRT
                crt.parent.mkdir(parents=True)
                crt.write_bytes(b'marker')
                (work / 'oracle').mkdir()
                (work / 'oracle/report.html').write_bytes(b'report')
                expected = SimpleNamespace(stdout=b'', stderr=b'')

                def run(_command, *, cwd, env):
                    self.assertFalse(crt.exists())
                    if outcome == 'missing':
                        self.report['module_paths'].clear()
                        del self.end[-2:]
                        return SimpleNamespace(returncode=1, stderr=b'ImportError: _duckdb DLL')
                    self.end[-1] = str(SYSTEM / CRT) if outcome == 'system' else 'D:/host/' + CRT
                    (cwd / 'report.html').write_bytes(b'report')
                    return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

                with patch('builtins.print'), patch.dict(os.environ, SystemRoot='C:/Windows'), \
                        patch.object(windows_modules, 'execute', run), \
                        patch.object(windows_modules, 'inspect_host_report', return_value=self.report):
                    args = ('standalone', exe, work, {}, db, db.read_bytes(), expected)
                    if outcome == 'other':
                        with self.assertRaises(AssertionError):
                            windows_modules.without_crt(*args)
                    else:
                        windows_modules.without_crt(*args)
                self.assertEqual(crt.read_bytes(), b'marker')


if __name__ == '__main__':
    unittest.main()
