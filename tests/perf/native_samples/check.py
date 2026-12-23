"""本机无需 Valgrind 的表格负控、PE 工具检查的范围检查。"""
import sys
from pathlib import Path
import tempfile
from unittest import TestCase, main

sys.path.insert(0, str(Path(__file__).resolve().parent))
from probes import clock_table, instructions, compact, checked_clock_output
from profile_native import setup


class Checks(TestCase):
    def test_clock(self):
        raw = '"0.140"|"100"|"0.14"|"100"|"<Total>"\n"0.08"|"57"|"0.14"|"100"|"A"\n"0.06"|"43"|"0.06"|"43"|"B"'
        total, own, inc = clock_table(raw)
        self.assertEqual((total, own['A'], inc['A']), (140000, 80000, 140000))
        with self.assertRaises(ValueError):
            clock_table(raw.splitlines()[0])
        with self.assertRaises(ValueError):
            clock_table('"0."|"0."|"0."|"0."|"<Total>"')
        self.assertNotIn('/', compact(type(own)({'/bad/name': 2}))[0][0])

    def test_banner(self):
        exp = Path('/tmp/one.er')
        banner = b'Creating experiment directory /tmp/one.er (Process ID: 22) ...\n'
        checked_clock_output(banner + b'ok', exp, b'ok')
        checked_clock_output(b'ok', exp, b'ok')
        for bad in [banner + b'bad', b'x\nok', banner.replace(b'one', b'bad') + b'ok']:
            with self.assertRaises(ValueError):
                checked_clock_output(bad, exp, b'ok')

    def test_ir(self):
        raw = 'events: Ir\nfn=A\n1 40\ncfn=B\ncalls=7 3\n2 200\nfn=B\n3 200\ntotals: 240'
        for prefix in ('', 'positions: line\n'):
            total, own, calls = instructions(prefix + raw)
            self.assertEqual((total, own['A'], own['B'], calls['A -> B']), (240, 40, 200, 7))
        for a, b in [('240', '440'), ('Ir', 'Ir Dr'), ('fn=A', 'fn=(8)'), ('totals:', 'unknown:')]:
            with self.assertRaises(ValueError):
                instructions(raw.replace(a, b))

    def test_pe_scope(self):
        with tempfile.TemporaryDirectory() as temp:
            setup(Path(temp))
            src = (Path(temp) / 'tool/Inspect.cs').read_text()
            self.assertIn('m0_summarize', src)
            self.assertIn('m0_weight', src)
            self.assertIn('RyuPy.Runtime', src)


if __name__ == '__main__':
    main()
