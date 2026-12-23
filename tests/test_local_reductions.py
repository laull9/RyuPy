"""拒绝串臂、掉观测、真实业务外包和顺序漂移；本文件不产生性能样本。"""
from pathlib import Path
import copy
import itertools
import tempfile
import unittest
from unittest.mock import patch

import profile_local_reductions as perf
from project_gate_contract import GateError


def valid():
    return dict(
        state='closed', synchronization_failure=None, container_transfer='synchronized',
        handles=0, managed_roots=0, pending_releases=0, active_leases=0, late_releases=0,
        cil_import_policy=dict(coverage='managed_import_and_native_finder_only', denials=0,
                               compiled_declarations=4, compiled_registrations=4, startup_covered=False,
                               python_cache_hits_covered=False, runtime_complete=False),
        execution_audit=dict(enabled=True, hook_installed=True, finalized=True, complete=False,
                             startup_complete=False, dropped_frames=0, coverage_failures=0, python_version='3.12.13',
                             runtime_frames=1, frames=[dict(phase='runtime', origin='call_carrier_glue', calls=1)]),
        bridge_calls=2, call_carriers=dict(native_live=0, managed_handles=0, code_origin_records=0,
                                           code_origin_active=0, native_calls=1),
        experimental_local_reductions=[0]*7, experimental_reduction_pins_released=True,
    )


class Controls(unittest.TestCase):
    def test_refuse_unproven_paths(self):
        base = valid()
        perf.validate(base, 'original', 'A')
        with self.assertRaises(GateError):
            perf.validate(base, 'original', 'B')
        with self.assertRaises(GateError):
            perf.validate(base, 'original', 'A', ordinary=True)
        switched = dict(base, experimental_local_reductions=perf.REDUCTIONS['original'])
        perf.validate(switched, 'original', 'B')
        with self.assertRaises(GateError):
            perf.validate(switched, 'original', 'A')
        for field, count in (('experimental_reduction_pins_released', False), ('handles', 1), ('synchronization_failure', 'unexpected'),
                             ('experimental_local_reductions', [1]*7)):
            with self.assertRaises(GateError):
                perf.validate(dict(base, **{field: count}), 'original', 'A')
        for group, key, value in [
            ('cil_import_policy', 'compiled_declarations', 3),
            ('cil_import_policy', 'denials', 1),
            ('execution_audit', 'complete', True),
            ('execution_audit', 'dropped_frames', 1),
            ('call_carriers', 'native_calls', 2),
            ('execution_audit', 'frames', [dict(phase='runtime', origin='python', calls=1, file='luhn.py',
                                               qualname='verify', first_line=1)]),
        ]:
            data = copy.deepcopy(base)
            data[group][key] = value
            with self.assertRaises(GateError):
                perf.validate(data, 'original', 'A')

    def test_balanced_drift(self):
        orders = list(itertools.permutations(('cp', 'A', 'B'))) * 2
        for control in ('stable', 'late', 'order', 'paired'):
            blocks = [{arm: {'ns': 100} for arm in order} for order in orders]
            for i, row in enumerate(blocks):
                if control == 'late' and i >= 6:
                    row['cp']['ns'] = 80
                if control == 'order' and list(row).index('B') < list(row).index('A'):
                    row['B']['ns'] = 125
                if control == 'paired' and i < 6:
                    row['B']['ns'], row['A']['ns'] = 108, 95
            entry = perf.summarize(blocks, orders, 'ns')
            self.assertEqual(entry['paired_B_over_A'], 1 if control == 'stable' else None)

    def test_two_arms_one_image_no_probes(self):
        expected = b'output', b'', {}
        commands = {'cp': (['python'], {}), **{arm: (['app'], perf.runtime(arm)) for arm in ('A', 'B')}}
        seen = []
        def fake(cmd, mode, env, *rest):
            self.assertFalse(set(env) & {'RYUPY_CPYTHON_REPORT', 'RYUPY_CPYTHON_EXECUTION_AUDIT', 'RYUPY_STATS'})
            seen.append(cmd[0])
            return expected, {'process_ns': 100}
        with tempfile.TemporaryDirectory() as work:
            with patch.object(perf, 'sample', fake):
                result = perf.paired(commands, Path(work), expected)
                self.assertEqual(len(result['blocks']), 12)
                self.assertEqual(seen.count('app'), 26)
            for env in (perf.runtime('A'), dict(perf.runtime('B'), RYUPY_STATS='bad')):
                with self.assertRaises(GateError):
                    perf.paired(dict(commands, B=(['app'], env)), Path(work), expected)
            with self.assertRaises(GateError):
                perf.paired(dict(commands, B=(['recompiled'], perf.runtime('B'))), Path(work), expected)
            with patch.object(perf, 'sample', return_value=((b'wrong', b'', {}), {'process_ns': 200})):
                with self.assertRaises(GateError):
                    perf.paired(commands, Path(work), expected)


if __name__ == '__main__':
    unittest.main()
