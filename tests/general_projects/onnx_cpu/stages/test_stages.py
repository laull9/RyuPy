"""负控：压缩资源不得缺失或重复，跨时钟或载荷计数偏差不能进入统计。"""
from collections import Counter
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from onnx_cpu.stages.pack import mirror, unique
from onnx_cpu.stages.trace import phases, schedule


class TestStages(unittest.TestCase):
    def test_resource(self):
        with tempfile.TemporaryDirectory() as folder:
            exe, packed = Path(folder) / 'exe', Path(folder) / 'br'
            packed.write_bytes(b'ababa')
            exe.write_bytes(b'xababaz')
            self.assertEqual(unique(exe, packed), 1)
            for fake in [b'xababaabaBaababa', b'abababa', b'xababxz', b'abab']:
                exe.write_bytes(fake)
                with self.assertRaises(AssertionError):
                    unique(exe, packed)

    def test_entry(self):
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder) / 'dist'
            dist.mkdir()
            (dist / 'app').write_bytes(b'abc')
            raw = dist.parent / 'payload'
            mirror(dist, raw)
            self.assertTrue(raw.read_bytes().startswith(b'RYUPYOF1' + struct.pack('<I3sI', 3, b'app', 1)))
            raw.unlink()
            for bad in (b'probe', b'../app', b''):
                with self.assertRaises(AssertionError):
                    mirror(dist, raw, entry=bad)
            (dist / 'app').rename(dist / 'probe')
            mirror(dist, raw, entry=b'probe')
            self.assertTrue(raw.read_bytes().startswith(b'RYUPYOF1' + struct.pack('<I5sI', 5, b'probe', 1)))

    def test_accounting(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'trace'
            row = [10**9, 2, 3, 4, 18, 19, 21, 28, 31, 3, 2, 2, 2, 1, 1, 9, 20, 5, 2, 1, 3]
            def parse(values):
                path.write_bytes(struct.pack('<21q', *values))
                return phases(path, dict(first_ns=23, exit_ns=32),
                              dict(compressed=9, raw=20, file_bytes=5, files=1, nodes=3),
                              [1, 24, 33])
            result = parse(row)
            self.assertEqual(sum(result['stages_ns'].values()), 32)
            self.assertEqual(result['stages_ns']['validation_tracking_rest'], 3)
            for index in (0, 1, 6, 7, 10, 15, 16, 17, 19, 20):
                bad = row.copy()
                bad[index] += 20
                with self.assertRaises(AssertionError):
                    parse(bad)

    def test_balance(self):
        rows = list(schedule())
        self.assertEqual(len(rows), 20)
        for i in range(4):
            self.assertEqual(Counter(row[i] for row in rows), Counter('DSIT' * 5))
        self.assertEqual(Counter(row[i:i+2] for row in rows for i in range(3)),
                         Counter({a+b: 5 for a in 'DSIT' for b in 'DSIT' if a != b}))


if __name__ == '__main__':
    unittest.main()
