"""Linux CPU/峰值按本次子进程独占回收；拒绝遗漏审计键和错误配对。"""
from collections import Counter
from pathlib import Path
import subprocess
import sys
import unittest

if sys.platform == 'linux':
    HERE = Path(__file__).resolve().parent
    sys.path[:0] = [str(HERE), str(HERE.parent)]
    from tcp_release import LIBS, orders, reap, signatures


@unittest.skipUnless(sys.platform == 'linux', 'Linux wait4')
class ReleaseTests(unittest.TestCase):
    def test_reports(self):
        def sample(n, **extra):
            sizes = {LIBS[0]: n, LIBS[1]: n, 'python/LICENSE': 1}
            report = dict(files=[dict(path=k, bytes=v) for k, v in sizes.items()],
                          enabled=True, **extra)
            return report, sizes
        report, sizes = sample(20)
        stock = signatures(report, sizes, False)
        b, plain = sample(10, libpython_strip_debug={'enabled': True})
        trim = signatures(b, plain, True)
        self.assertNotEqual(stock[0], trim[0])
        self.assertEqual(stock[1], trim[1])
        b['enabled'] = 1
        self.assertNotEqual(trim[1], signatures(b, plain, True)[1])
        del b['enabled']
        self.assertNotEqual(trim[1], signatures(b, plain, True)[1])
        with self.assertRaises(AssertionError):
            signatures(report, sizes, True)
        with self.assertRaises(AssertionError):
            signatures(b, sizes, True)
        b['files'].append(b['files'][0])
        with self.assertRaises(AssertionError):
            signatures(b, plain, True)

    def test_wait4(self):
        for code in (0, 7):
            stats = {}
            with subprocess.Popen([sys.executable, '-IB', '-c', f'raise SystemExit({code})']) as proc:
                self.assertEqual(reap(proc, stats), code)
                self.assertEqual(proc.wait(), code)
                self.assertGreater(stats['cpu_ms'], 0)
                self.assertGreater(stats['peak_kib'], 0)

    def test_balance(self):
        order = list(orders())
        self.assertEqual(len(order), 10)
        for i in range(5):
            self.assertEqual(Counter(row[i] for row in order), Counter('PABKC'*2))
        for a in 'PABKC':
            for b in set('PABKC') - {a}:
                self.assertEqual(sum(a+b in row for row in order), 2)
                self.assertEqual(sum(row.index(a) < row.index(b) for row in order), 5)


if __name__ == '__main__':
    unittest.main()
