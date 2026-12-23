"""阶段臂映射、次序平衡和体积/墙钟折中控件。"""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from onnx_cpu.brotli.trace import frontier, orders


class TestProfiles(unittest.TestCase):
    def test_schedule(self):
        for probe, count in ((False, 20), (True, 8)):
            rows = orders(probe)
            self.assertEqual(len(rows), count)
            for i in range(4):
                self.assertEqual(Counter(row[i] for row in rows), Counter('SABC' * (count // 4)))
            self.assertEqual(Counter(row[i:i+2] for row in rows for i in range(3)),
                             Counter({a+b: count // 4 for a in 'SABC' for b in 'SABC' if a != b}))

    def test_size_speed_tradeoff(self):
        profiles = {a: dict(outer_bytes=x) for a, x in zip('SABC', [100, 150, 100, 90])}
        rows = [{a: dict(first_ns=x) for a, x in zip('SABC', xs)}
                for xs in [[100, 90, 100, 120], [100, 90, 101, 120], [100, 500, 150, 120]]]
        self.assertEqual(frontier(rows, profiles), ['S', 'A', 'C'])
        profiles['A']['outer_bytes'] = 90
        self.assertEqual(frontier(rows, profiles), ['A'])


if __name__ == '__main__':
    unittest.main()
