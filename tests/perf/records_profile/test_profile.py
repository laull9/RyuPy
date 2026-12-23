"""不依赖编译器的时钟、归档、输出和负控。"""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from attribution import ROOT, sample, stages, stamped
from records_profile.payload import archive


class TestProfile(unittest.TestCase):
    def test_stages(self):
        row = [10**9, 2, 3, 4, 18, 19, 21, 28, 31, 3, 2, 2, 2, 1, 1, 9, 20, 5, 2, 1, 3]
        def parse(values):
            return stages(struct.pack('<21q', *values), 1, 33,
                          dict(compressed=9, raw=20, file_bytes=5, files=1, nodes=3))
        parts = parse(row)['parts_ns']
        self.assertEqual(sum(parts.values()), 32)
        self.assertEqual(parts['child_wait'], 7)
        for index in (0, 1, 6, 7, 10, 15, 16, 17, 19, 20):
            bad = row.copy()
            bad[index] += 20
            with self.assertRaises(AssertionError):
                parse(bad)

    def test_mirror(self):
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            dist = base / 'dist'
            dist.mkdir()
            (dist / 'records').write_bytes(b'test')
            archive(dist, base / 'raw')
            self.assertTrue((base / 'raw').read_bytes().startswith(b'RYUPYOF1\x07\0\0\0records\x01\0\0\0'))
            (dist / 'records').rename(dist / 'other')
            with self.assertRaises(AssertionError):
                archive(dist, base / 'bad')

    def test_real_cp(self):
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            (base / '空 目录').mkdir()
            tmp = base / '解包'
            tmp.mkdir()
            env = dict(TMPDIR=str(tmp), HOME=root, PATH='/nonexistent', LC_ALL='C.UTF-8')
            src = ROOT / 'tests/benchmarks/records.py'
            dst = base / 'records.py'
            dst.write_text(stamped(src.read_text()))
            _, expected = sample([sys.executable, '-B', src], base, env)
            row, _ = sample([sys.executable, '-B', dst], base, env, expected, clock=True)
            self.assertGreater(row['wall_ns'], sum(row['work_ns'].values()))
            with self.assertRaises(AssertionError):
                sample([sys.executable, '-c', 'print(1)'], base, env, expected)
            with self.assertRaises(AssertionError):
                sample([sys.executable, '-c', 'import sys;print(1,file=sys.stderr)'], base, env)


if __name__ == '__main__':
    unittest.main()
