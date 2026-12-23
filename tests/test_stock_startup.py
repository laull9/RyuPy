"""无性能结论。破坏时钟、计数、ELF 符号、载荷、全局漂移的反证。"""
import copy
from pathlib import Path
import struct
import tempfile
import unittest

from general_projects.onnx_cpu.stages.pack import mirror, unique
from project_gate_contract import GateError
from profile_stock_startup import finish, rounds, stages
from stock_startup_inventory import API, LIBS, compare, grouped, verify_exports


class Controls(unittest.TestCase):
    def test_missing_api(self):
        api = [(k, 'FUNC', 'GLOBAL', 'DEFAULT') for k in API]
        verify_exports(api)
        for missing in api:
            with self.assertRaises(GateError):
                verify_exports([v for v in api if v != missing] + [(missing[0], 'OBJECT', 'GLOBAL', 'DEFAULT')])

    def test_aliases_and_pair(self):
        rows = {name: {'bytes': 200} for name in LIBS}
        rows.update(entry={'bytes': 31}, **{'foo.dbg': {'bytes': 8}})
        buckets = grouped(rows, {'.debug_info': 20, '.rela.debug_info': 8})
        self.assertEqual(buckets['libpython_debug_and_relocations'], 56)
        self.assertEqual(sum(buckets.values()), 439)
        base = dict(provider_normalized='p', exports='e', file_count=4, nonlib='x',
                    strip=None, libpython=dict(bytes=200, sha256='a'))
        trim = dict(base, strip={'schema': 1}, libpython=dict(bytes=172, sha256='b'))
        compare(base, trim)
        for k in ('exports', 'nonlib', 'provider_normalized', 'file_count'):
            with self.assertRaises(GateError):
                compare(base, dict(trim, **{k: None}))

    def test_no_marker_needed(self):
        archive = dict(compressed=9, raw=20, file_bytes=5, files=1, nodes=3)
        ticks = [10**9, 2, 3, 4, 18, 19, 21, 28, 31, 3, 2, 2, 2, 1, 1, 9, 20, 5, 2, 1, 3]

        def decode(data, main=5):
            return stages(struct.pack('<21q', *data), 1, 36, 32, archive, main)

        result = decode(ticks)
        self.assertEqual(sum(result['parts_ns'].values()), 32)
        self.assertEqual(result['parts_ns']['child_load_and_exit_other'], 2)
        self.assertEqual(result['extract_ns'], 14)
        for index in range(21):
            bad = ticks.copy()
            bad[index] = -1
            with self.assertRaises(GateError):
                decode(bad)
        with self.assertRaises(GateError):
            decode(ticks, main=8)

    def test_missing_resource(self):
        with tempfile.TemporaryDirectory() as root:
            exe = Path(root)/'entry'
            raw = Path(root)/'payload'
            dist = Path(root)/'dist'
            dist.mkdir()
            with self.assertRaises(AssertionError):
                mirror(dist, raw, entry=b'entry')
            (dist/'entry').write_bytes(b'example')
            mirror(dist, raw, entry=b'entry')
            exe.write_bytes(raw.read_bytes()[:-1])
            with self.assertRaises(AssertionError):
                unique(exe, raw)

    def test_global_drift(self):
        rows = rounds(lambda _: dict(process_ns=100), ('cp', 'A', 'B'))
        probes = rounds(lambda _: dict(process_ns=100), 'SIT')
        cases = dict(app=dict(official=rows, diagnostic_only=dict(A=probes)))
        self.assertEqual(finish(cases)['timing_status'], 'diagnostic-only')
        calls = []

        def drift(key):
            calls.append(key)
            return dict(process_ns=125 if key == 'S' and len(calls) > 21 else 100)

        cases = copy.deepcopy(cases)
        cases['app']['diagnostic_only']['B'] = rounds(drift, 'SIT')
        self.assertEqual(finish(cases)['failed_drift'], ['app-probe-B'])
        self.assertIsNone(cases['app']['official']['process_ns']['paired_B_over_A'])


if __name__ == '__main__':
    unittest.main()
