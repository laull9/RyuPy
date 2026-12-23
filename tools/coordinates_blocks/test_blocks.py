"""Synthetic launch/pressure checks only. No runtime build or performance evidence."""
from itertools import permutations
import unittest
import json
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import blocks as b


def snapshot(t, **values):
    return dict(start=t, end=t, config={'cpu': 'A'},
                counters=dict(dict(steal=0, throttled=0, throttled_us=0, some=0, full=0), **values))


class Controls(unittest.TestCase):
    def test_cpu_boundaries_and_invalid(self):
        start = snapshot(0)
        t = 1_000_000_000
        b.check_block(start, snapshot(t, some=50000, full=10000), start['config'])
        for field, value in [('some', 50001), ('full', 10001), ('throttled', 1),
                             ('throttled_us', 1), ('steal', 1), ('some', -1)]:
            with self.assertRaises(b.GateError):
                b.check_block(start, snapshot(t, **{field: value}), start['config'])
        with self.assertRaises(b.GateError):
            b.check_block(start, snapshot(t), {'cpu': 'B'})
        with patch.object(b.Path, 'read_text', side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                b.host()

    def test_cgroup_receipt_and_failed_preflight(self):
        def content(path):
            return {'cgroup': '0::/test.scope', 'cpu.max': 'max 100000', 'online': '0-1',
                    'cpu.stat': 'nr_throttled 0\nthrottled_usec 0',
                    'stat': 'cpu 1 2 3 4 5 6 7 0 0 0',
                    'cpu.pressure': 'some avg10=0 total=0\nfull avg10=0 total=0'}[path.name]
        with tempfile.TemporaryDirectory() as root, patch.object(b, 'identity', return_value={'head': 'test'}):
            file = b.Path(root) / 'test.json'
            with patch.object(b.Path, 'read_text', content), \
                 patch.object(b.Path, 'stat', return_value=SimpleNamespace(st_ino=1)), \
                 patch.object(b.os, 'sched_getaffinity', return_value={0, 1}):
                b.preflight(file)
            receipt = json.loads(file.read_bytes())
            self.assertEqual(receipt['status'], 'ready')
            self.assertEqual(receipt['machine']['counters'], snapshot(0)['counters'])
            self.assertEqual(receipt['machine']['config']['quota'], 'max 100000')
            with patch.object(b, 'host', side_effect=FileNotFoundError), self.assertRaises(FileNotFoundError):
                b.preflight(file)
            self.assertEqual(json.loads(file.read_bytes())['status'], 'invalid-no-result')

    def test_fixed_plan_and_mismatch(self):
        self.assertEqual(b.p.orders(), list(permutations(('cp','A','B'))) * 2)
        self.assertEqual(tuple(b.p.MODES), ('standalone', 'onefile'))
        self.assertEqual(b.p.DRIFT_LIMIT, 1.10)
        self.assertEqual(sum(b.repetitions(n, mode) * 36 for n, _ in b.p.CASES
                             for mode in b.p.MODES), 3672)
        rows = [{a: dict(process_ns=1) for a in b.p.orders()[0]} for _ in range(13)]
        self.assertEqual(b.pooled(rows, 'tomli', 'standalone', 0)['A']['process_ns'], 13)
        for broken in [rows[:12], rows + rows[:1], rows[:12]+[dict(reversed(rows[0].items()))]]:
            with self.assertRaises(b.GateError):
                b.pooled(broken, 'tomli', 'standalone', 0)
        with self.assertRaises(b.GateError):
            b.check_receipt((b'wrong', b'', {}), (b'ok', b'', {}), None, 'A')

    def test_full_matrix_and_drift(self):
        records, jobs = {}, {}
        streams = b'ok', b'', {}
        for name, _ in b.p.CASES:
            records[name] = {}
            for mode in b.p.MODES:
                jobs[name,mode] = ({a: ([a], {}) for a in ('cp','A','B')},
                                   dict.fromkeys(('cp','A','B'), streams))
                records[name][mode] = dict(repetitions=b.repetitions(name,mode), blocks=[], samples=[],
                                           stats={a:{'process': {}} for a in 'AB'})

        def fake(cmd, mode, env, scratch, streaming):
            self.assertNotIn('RYUPY_STATS', env)
            stats = dict(process_ns=100 if cmd[0] != 'B' else 80)
            if streaming:
                for k in ('ready_ns','first_ns','warmup_ns','batch_ns','stop_ns'):
                    stats[k] = stats['process_ns'] // 10
            return streams, stats

        with patch.object(b, 'host', side_effect=[snapshot(0), snapshot(10**9)] * 168), \
             patch.object(b, 'sample', side_effect=fake) as process:
            b.execute(records, jobs, snapshot(0)['config'], None)
        self.assertEqual(process.call_count, 3672)
        report = dict(cases=records)
        b.p.finish(report)
        self.assertTrue(report['consistent_decrease'])
        for exc in (OSError(), b.GateError('late identity mismatch'), TimeoutError()):
            failed = json.loads(json.dumps(report))
            b.invalidate(failed, exc)
            self.assertFalse(failed['complete'])
            self.assertIsNone(failed['consistent_decrease'])
            self.assertNotIn('paired_B_over_A', json.dumps(failed))
            self.assertNotIn('by_order', json.dumps(failed))
        for row in records['docopt']['standalone']['blocks'][6:]:
            row['A']['process_ns'] *= 2
        b.p.finish(report)
        self.assertIsNone(report['consistent_decrease'])
        self.assertIsNone(records['batch_report']['onefile']['summary']['batch_ns']['paired_B_over_A'])
        b.invalidate(report, b.GateError('drift'))
        self.assertNotIn('summary', records['batch_report']['onefile'])
        self.assertIn('process_ns', records['docopt']['standalone']['drift_failures'])


if __name__ == '__main__':
    unittest.main()
