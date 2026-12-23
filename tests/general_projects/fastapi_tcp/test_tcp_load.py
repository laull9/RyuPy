"""负载测量的负例和统计控制；不构建或模拟可发布产物。"""
import contextlib
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tcp_load as load


class LoadControls(unittest.TestCase):
    def test_statistics(self):
        sample = dict(latency_ns=list(range(1_000_000, 21_000_000, 1_000_000)),
                      elapsed_ns=250_000_000)
        self.assertEqual(load.stats(sample), dict(rps=80, p50_ms=10.5, p95_ms=19))
        with self.assertRaises(AssertionError):
            load.stats(dict(sample, elapsed_ns=100))

    def test_paired_ratios_not_ratios_of_medians(self):
        def item(ms):
            sample = dict(latency_ns=[1], elapsed_ns=ms * 1_000_000)
            return dict(startup_ms=ms, work_ms=2*ms, stop_ms=ms, process_ms=4*ms,
                        read=sample, write=sample)
        rows = [dict(oracle=item(a), standalone=item(b)) for a, b in [(1, 2), (2, 6), (6, 3)]]
        result = load.summarize(rows)['standalone']
        self.assertEqual(result['paired_startup_ratio'], 2)
        self.assertEqual(result['paired_process_ratio'], 2)
        self.assertEqual(result['paired_read_rps_ratio'], 0.5)
        self.assertEqual(result['paired_write_rps_ratio'], 0.5)

    def test_full_process_includes_verified_shutdown(self):
        record = dict(startup_ms=100, work_ms=20, stop_ms=4, process_ms=124,
                      exit_code=0, combined_log_sha256='ok')
        load.check_process(record, 'ok')
        for change in (dict(process_ms=120), dict(exit_code=1), dict(combined_log_sha256='bad'),
                       dict(stop_ms=0, process_ms=120)):
            with self.assertRaises(AssertionError):
                load.check_process(dict(record, **change), 'ok')

    def test_batch_rejects_cache_reconnect_and_errors(self):
        conn = Mock()
        response = conn.getresponse.return_value
        response.read.return_value = b'{}'
        response.getheader.side_effect = {'Content-Type': 'application/json'}.get
        response.status, response.will_close = 200, False
        request = [('GET', load.endpoint(1), None)]
        self.assertEqual(load.batch(conn, request, 200)[0], [b'{}'])
        for status, close, cache in [(500, False, None), (200, True, None), (200, False, 'HIT')]:
            response.status, response.will_close = status, close
            response.getheader.side_effect = {'Content-Type': 'application/json', 'X-Cache': cache}.get
            with self.assertRaises(AssertionError):
                load.batch(conn, request, 200)
        response.getheader.side_effect = {'Content-Type': 'application/json'}.get
        conn.request.side_effect = lambda *_: setattr(conn, 'sock', object())
        with self.assertRaises(AssertionError):
            load.batch(conn, request, 200)

    def test_stale_read_short_batch_or_missing_commit(self):
        row = dict(load.payload(1, '更新'), id='test')
        expected = {1: row}
        load.check_reads([load.encode(row)], [1], expected)
        with self.assertRaises(AssertionError):
            load.check_reads([load.encode(dict(row, id='other'))], [1], expected)
        with self.assertRaises(ValueError):
            load.check_reads([], [1], expected)
        with tempfile.TemporaryDirectory() as work:
            db = Path(work).resolve() / 'result.db'
            with contextlib.closing(sqlite3.connect(db)) as con:
                con.execute('CREATE TABLE players (id, firstName, lastName, position, squadNumber)')
                con.execute('INSERT INTO players VALUES (:id, :firstName, :lastName, :position, :squadNumber)', row)
                con.commit()
                load.check_db(db, expected)
                con.execute("UPDATE players SET firstName='预热001'")
                con.commit()
                with self.assertRaises(AssertionError):
                    load.check_db(db, expected)


if __name__ == '__main__':
    unittest.main()
