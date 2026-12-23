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

    stats = dict(main_ms=2.5, alloc_bytes=998, gc0=2, gc1=1, gc2=0,
                 gc_pause_ms=0.1, jit_ms=0, jit_methods=0, heap_bytes=1001)

    def test_stats_only_complete_native_fresh_records(self):
        target = self.root / 'report'
        target.write_text(json.dumps(self.stats))
        self.assertEqual(cost.allocation_record(target), self.stats)
        for bad in ({}, dict(self.stats, extra=0), dict(self.stats, alloc_bytes=True),
                    dict(self.stats, gc0=-1), dict(self.stats, gc1=4), dict(self.stats, jit_methods=1),
                    dict(self.stats, main_ms=float('nan')), dict(self.stats, gc_pause_ms=float('inf'))):
            target.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                cost.allocation_record(target)
        target.write_text('{"main_ms":9,' + json.dumps(self.stats)[1:])
        with self.assertRaises(ValueError):
            cost.allocation_record(target)
        target.write_text(json.dumps(self.stats))
        other = self.root / 'other'
        other.hardlink_to(target)
        with self.assertRaises(cost.GateError):
            cost.allocation_record(target)
        other.unlink()
        other.symlink_to(target)
        with self.assertRaises(cost.GateError):
            cost.allocation_record(other)

    def test_private_record_per_process_and_drift(self):
        app = self.root / 'entry'
        app.write_bytes(b'dummy')
        arms = {'oracle': ([app], {}), 'onefile': ([app], {})}
        streams = (b'ok', b'', {})
        before = cost.digest(app), cost.digest(app)
        seen = []

        def observe(command, mode, env, root, streaming, stats_target):
            self.assertEqual(mode, 'onefile')
            self.assertEqual(str(stats_target), env['RYUPY_STATS'])
            self.assertFalse(stats_target.exists())
            self.assertTrue(all(not old.parent.exists() for old in seen))
            self.assertNotIn(stats_target, seen)
            seen.append(stats_target)
            stats_target.write_text(json.dumps(self.stats))
            return streams, {'worker': [1, '2', 3, 4]}

        with mock.patch.object(cost, 'sample', side_effect=observe):
            for streaming in (False, True):
                record = cost.allocations(arms, self.root, streaming, streams, before)
                self.assertEqual(record['process'], self.stats)
                self.assertEqual(record['stdin'], cost.SEEDS if streaming else 'DEVNULL')
            with self.assertRaisesRegex(cost.GateError, '业务流'):
                cost.allocations(arms, self.root, False, (b'bad', b'', {}), before)
            app.write_bytes(b'changed')
            with self.assertRaisesRegex(cost.GateError, '统计前'):
                cost.allocations(arms, self.root, False, streams, before)

    def test_absent_worker_or_wrong_inheritance_fails(self):
        process = mock.Mock(pid=9)
        process.poll.return_value = 0
        with self.assertRaisesRegex(cost.GateError, '未捕获'):
            cost.inherited_worker(process, Path('binary'), self.root, self.root/'stats')
        process.poll.return_value = None
        state = {'worker': {'identity': [11, '1', 0, 1]}}
        with mock.patch.object(cost, 'snapshot', return_value=state), \
             mock.patch.object(Path, 'read_bytes', return_value=b'RYUPY_STATS=/stale\x00'), \
             self.assertRaisesRegex(cost.GateError, '未继承'):
            cost.inherited_worker(process, Path('binary'), self.root, self.root/'stats')

    def test_probe_pipe_preserves_cli_and_streams(self):
        for streaming, script in [(False, 'printf "hello\\n"'),
                                  (True, 'echo ready; while read n; do [ "$n" = stop ] && exit 0; echo "$n"; done')]:
            command = [Path('/bin/sh'), '-c', script]
            expected, _ = cost.sample(command, 'oracle', {}, self.root, streaming)
            with tempfile.TemporaryDirectory(dir=self.root) as private, \
                 mock.patch.object(cost, 'inherited_worker', return_value={'worker': 1}):
                actual, proof = cost.sample(command, 'onefile', {}, self.root, streaming,
                                            stats_target=Path(private) / 'probe')
            self.assertEqual(actual, expected)
            self.assertEqual(proof, {'worker': 1})

    def test_sync_exit_does_not_rescue_decoys(self):
        # 非产品：模拟独立 worker 已核验，但退出只留下旁路文件，不得猜测统计位置。
        binary = Path('/bin/echo')
        arms = {'oracle': ([binary], {}), 'onefile': ([binary], {})}
        before = (cost.digest(binary),) * 2
        (self.root / 'stats.json').write_text(json.dumps(self.stats))
        with mock.patch.object(cost, 'inherited_worker', return_value={'worker': 1}), \
             self.assertRaises(FileNotFoundError):
            cost.allocations(arms, self.root, False, (b'\n', b'', {}), before)
        with tempfile.TemporaryDirectory(dir=self.root) as private:
            target = Path(private) / 'stats.json'
            def premature(process, app, tmp, path):
                path.write_text(json.dumps(self.stats))
                return {'worker': 1}
            with mock.patch.object(cost, 'inherited_worker', side_effect=premature), \
                 self.assertRaisesRegex(cost.GateError, '释放前'):
                cost.sample([binary], 'onefile', {}, self.root, False, stats_target=target)

    def test_coordinate_receipts_per_product_and_missing_observer(self):
        import profile_text_coordinates as profile
        src = self.root / 'src.py'
        src.write_text('pass')
        images = {arm: {mode: self.root / (arm + mode) for mode in profile.MODES} for arm in 'AB'}
        for paths in images.values():
            for file in paths.values():
                file.write_text(file.name)
        oracle = ([Path(sys.executable), '-SB', src], {})
        streams = (b'ok\n', b'', {})
        observed = []

        def fake(command, mode, env, root, streaming, observe=False, *, stats_target=None):
            if 'RYUPY_STATS' not in env:
                return streams, dict(process_ns=1)
            target = Path(env['RYUPY_STATS'])
            self.assertEqual(target if mode == 'onefile' else None, stats_target)
            self.assertFalse(any(old.parent.exists() for _, old in observed))
            observed.append((command[0], target))
            if command[0] != images['B']['standalone']:
                target.write_text(json.dumps(self.stats))
            return streams, {}

        with mock.patch.object(cost, 'sample', side_effect=fake), \
             mock.patch.object(profile, 'sample', side_effect=fake):
            for mode in profile.MODES:
                result = profile.measure(oracle, images, mode, self.root, False, {}, collect=True)
                self.assertEqual(len(result['blocks']), 12)
                for arm in 'AB':
                    row = result['stats'][arm]
                    if (mode, arm) == ('standalone', 'B'):
                        self.assertEqual(row['status'], 'unknown')
                        continue
                    self.assertEqual(row['worker_env_checked'], mode == 'onefile')
                    self.assertEqual(row['image_sha256'], cost.digest(images[arm][mode]))
                    self.assertEqual(row['source_sha256'], cost.digest(src))
                    self.assertEqual(row['process'], self.stats)
        self.assertEqual([p for p, _ in observed], [images[a][m] for m in profile.MODES for a in 'AB'])

    def test_coordinate_whole_group_or_no_result(self):
        import profile_text_coordinates as profile
        self.assertEqual(set(profile.ORIGINALS), {'tomli', 'tabulate', 'sortedcontainers'})
        self.assertEqual(set(dict(profile.CASES)['batch_report']), set(profile.ORIGINALS))
        report = {'cases': {}}
        for name, _ in profile.CASES:
            case = report['cases'][name] = {}
            for mode in profile.MODES:
                blocks = [{a: dict(process_ns=n, batch_ns=n) for a, n in zip(('cp', 'A', 'B'), (100, 100, 98))}
                          for _ in profile.orders()]
                case[mode] = dict(blocks=blocks, stats={a: dict(process=self.stats) for a in 'AB'})
        profile.finish(report)
        self.assertTrue(report['consistent_decrease'])
        batch = report['cases']['batch_report']['onefile']
        for row, order in zip(batch['blocks'], profile.orders()):
            if order.index('B') < order.index('A'):
                row['B']['batch_ns'] = 101
        profile.finish(report)
        self.assertFalse(report['consistent_decrease'])
        for row in report['cases']['tomli']['standalone']['blocks'][6:]:
            row['cp']['process_ns'] = 150
        profile.finish(report)
        self.assertEqual(report['timing_status'], 'unstable-no-result')
        self.assertIsNone(report['consistent_decrease'])
        self.assertIsNone(batch['summary']['batch_ns']['paired_B_over_A'])
        del batch['stats']['B']
        profile.finish(report)
        self.assertFalse(report['complete'])
        self.assertEqual(report['allocation_audit']['unknown'], [['batch_report', 'onefile', 'B']])
        self.assertIsNone(batch['summary']['process_ns']['paired_B_over_A'])

    def test_profile_observes_after_timing_only(self):
        entry = self.root / 'test.py'
        entry.write_text('print("ok")')
        arms = {'oracle': ([Path(sys.executable), '-IBS', entry], {}),
                'onefile': ([Path('/bin/echo'), 'ok'], {})}
        original = dict.fromkeys(arms, (b'ok\n', b''))
        pending = {}
        with mock.patch.object(cost, 'allocations', return_value='later') as observe:
            result = cost.benchmark(arms, self.root, False, original, pending=pending, case='first')
            self.assertEqual(len(result['blocks']), 12)
            observe.assert_not_called()
            self.assertEqual(pending['first'](), 'later')
            observe.assert_called_once()


if __name__ == '__main__':
    unittest.main()
