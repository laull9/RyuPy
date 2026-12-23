"""正反对照：不降低非预期 stderr 的验收强度。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from diagnostics import inference_stderr

KNOWN = (b'2026-12-12 19:29:30.117953677 '
         b'[W:onnxruntime:Default, device_discovery.cc:164 DiscoverDevicesForPlatform] '
         b'GPU device discovery failed: device_discovery.cc:89 ReadFileContents Failed to open file: '
         b'"/sys/class/drm/card0/device/vendor"')


class DiagnosticTests(unittest.TestCase):
    def test_exact_linux_warning(self):
        for message in (KNOWN, b'\x1b[0;93m' + KNOWN + b'\x1b[m'):
            self.assertEqual(inference_stderr(message + b'\n', 'linux'), (b'', True))

    def test_not_a_general_warning_filter(self):
        unexpected = KNOWN.replace(b'card0', b'card1') + b'\n'
        self.assertEqual(inference_stderr(unexpected, 'linux'), (unexpected, False))
        self.assertEqual(inference_stderr(KNOWN, 'linux'), (KNOWN, False))
        for platform in ('darwin', 'win32'):
            self.assertEqual(inference_stderr(KNOWN + b'\n', platform), (KNOWN + b'\n', False))

    def test_other_raw_output_and_duplicate_are_preserved(self):
        warning = KNOWN + b'\n'
        self.assertEqual(inference_stderr(b'first\n' + warning + warning + b'last', 'linux'),
                         (b'first\n' + warning + b'last', True))


if __name__ == '__main__':
    unittest.main()
