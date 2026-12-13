"""项目成本门的否证。小进程只验证观察和计时合同，绝不当作 NativeAOT 产品。"""
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import project_cost as cost


class Controls(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_paired_ratios_expose_order_drift(self):
        rows = [dict(oracle=dict(process_ns=a), onefile=dict(process_ns=b))
                for a, b in [(1, 2), (2, 6), (6, 3), (10, 50)]]
        self.assertEqual(cost.summarize(rows)['onefile']['process_ns'],
                         dict(median=4.5, paired_cost_vs_cp=2.5, first_half=2.5, last_half=2.75))

    def test_nonzero_output_and_files_cannot_pass(self):
        def arm(script):
            return ([Path('/bin/sh'), '-c', script], {'PATH': ''})
        for script in ('exit 7', 'echo mismatch', 'echo ok; echo error >&2', 'echo ok; echo wrong > data'):
            with self.subTest(script=script), self.assertRaises(cost.GateError):
                cost.benchmark({'oracle': arm('echo ok'), 'onefile': arm(script)}, self.root, False)
        with self.assertRaisesRegex(cost.GateError, '原项目门'):
            cost.benchmark({'oracle': arm('echo ok')}, self.root, False, {'oracle': (b'old', b'')})

    def test_only_warning_source_prefix_can_move(self):
        raw = b'/old/pkg/x.py:9: SyntaxWarning: /old/message\n/old/plain\n'
        self.assertEqual(cost.warning_paths(raw, Path('/old'), Path('/new')),
                         b'/new/pkg/x.py:9: SyntaxWarning: /old/message\n/old/plain\n')

        for opaque in (b'/old/a.py: SyntaxWarning: not a header', b'/old/a.py:4: UserWarning: unchanged',
                       b'/older/a.py:4: SyntaxWarning: different root'):
            self.assertEqual(cost.warning_paths(opaque, Path('/old'), Path('/new')), opaque)

    def test_wrong_exe_and_non_child_rejected(self):
        own = Path(sys.executable)
        actual = cost.proc_info(os.getpid(), own, False)
        self.assertGreater(actual['VmHWM_KiB'], 0)
        with self.assertRaises(cost.GateError):
            cost.proc_info(os.getpid(), Path('/bin/sh'), False)
        with self.assertRaises(cost.GateError):
            cost.snapshot(os.getpid(), 'onefile', own, self.root)

    def test_stale_observation_rejected_without_affecting_hot_path(self):
        # 协议模拟仅验证 PID 复用/工作期间换进程时拒收。
        script = 'echo ready; while read n; do [ "$n" = stop ] && exit 0; echo "$n"; done'
        command = [Path('/bin/sh'), '-c', script]
        states = [{'worker': {'identity': [9, start, 1, 2]}} for start in ('1', '2')]
        with mock.patch.object(cost, 'snapshot', side_effect=states) as observe:
            cost.sample(command, 'oracle', {}, self.root, True, False)
            observe.assert_not_called()
            with self.assertRaisesRegex(cost.GateError, '进程被替换'):
                cost.sample(command, 'oracle', {}, self.root, True, True)

    def test_fail_closed_on_missing_or_relabelled_module(self):
        root = self.root
        (root / 'app').write_bytes(b'test')
        manifest = root / 'ryupy-artifact.json'
        data = dict(kind='ryupy-native-aot-artifact', schema_version=1,
                    target=dict(rid='linux-x64'), toolchain=dict(sdk_version='10.0.403'),
                    artifacts=[dict(relative_path='app', size=4, sha256='', role='native_executable')],
                    entry=dict(module_id=0),
                    modules=[dict(id=0, name='__main__'), dict(id=1, name='pkg')],
                    sources=[dict(module_id=0, module_name='__main__', logical_source='entry/app.py'),
                             dict(module_id=1, module_name='pkg', logical_source='modules/pkg.py')])
        manifest.write_text(json.dumps(data))
        with mock.patch.object(cost, 'image_header'):
            result = cost.product(root, 'app', ['pkg'])
            self.assertEqual(result['dynamic_execution'], 'unknown')
            self.assertEqual(result['standalone_bytes'], 4 + manifest.stat().st_size)
            with self.assertRaises(cost.GateError):
                cost.product(root, 'app', ['other'])
            data['modules'][1]['name'] = 'renamed'
            manifest.write_text(json.dumps(data))
            with self.assertRaises(cost.GateError):
                cost.product(root, 'app', ['renamed'])
            (root / 'libpython.so').touch()
            with self.assertRaises(ValueError):
                cost.product(root, 'app', ['pkg'])


if __name__ == '__main__':
    unittest.main()
