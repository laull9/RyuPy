"""配对诊断的负控：同大小篡改、审计语义、次序分层、首响应握手。"""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import report_pair as pair
import run as stock


class Evidence(unittest.TestCase):
    def test_equal_lengths_do_not_prove_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / 'a', Path(folder) / 'b'
            report = {'schema': 1, 'interface_catalog': {'schema': 1, 'name': 'a  b', 'ok': True}}
            for root in a, b:
                root.mkdir()
                (root / pair.CONFIG).write_bytes(b'{}')
                (root / 'libryupy_cpython.so').write_bytes(b'xy')
                (root / pair.REPORT).write_text(json.dumps(report, indent=2 if root == a else None))
            self.assertEqual(pair.compare(a, b, report), 2)
            for key, value in [('name', 'a b'), ('ok', 1)]:
                bad = json.loads(json.dumps(report))
                bad['interface_catalog'][key] = value
                with self.assertRaises(AssertionError):
                    pair.compare(a, b, bad)
            for name in pair.CONFIG, 'libryupy_cpython.so':
                path = b / name
                saved = path.read_bytes()
                path.write_bytes(b'xx')
                with self.assertRaises(AssertionError):
                    pair.compare(a, b, report)
                path.write_bytes(saved)
            (b / 'unexpected.so').touch()
            with self.assertRaises(AssertionError):
                pair.compare(a, b, report)

    def test_full_manifest_required_in_both_layouts(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            archive = 'https://example.invalid/20260211/cpython-3.11.14+20260211-x86_64-unknown-linux-gnu'
            report = {'schema': 1, 'interface_catalog': {'schema': 1}, 'archive_url': archive,
                      'python_version': '3.11.14', 'files': [{'path': 'python/lib.so', 'bytes': 3}],
                      'distribution_source': {'install_archive': archive, 'metadata_archive': archive,
                                              'project': 'python-build-standalone'}}
            for mode in 'standalone', 'onefile':
                root = tmp / mode
                data = root / 'internal' if mode == 'standalone' else root
                (data / 'python').mkdir(parents=True)
                (data / 'python/lib.so').write_bytes(b'abc')
                (data / 'libryupy_cpython.so').write_bytes(b'xy')
                (data / pair.CONFIG).write_text(json.dumps({'schema': 1, 'python_version': '3.11.14',
                    'library': 'python/lib.so', 'shim': 'libryupy_cpython.so'}))
                (data / pair.REPORT).write_text(json.dumps(report))
                (root / 'app').write_bytes(b'host')
                manifest = {'toolchain': {'sdk_version': '10.0.403'}, 'artifacts': [
                    {'relative_path': k, 'size': v} for k, v in pair.inventory(root).items()]}
                def check():
                    (data / pair.MANIFEST).write_text(json.dumps(manifest))
                    return pair.audit(data, root, root / 'app', report, {}, 123, data, False)
                self.assertEqual(check()['provider_runtime_files_equal'], 3)
                manifest['artifacts'][0]['size'] += 1
                with self.assertRaises(AssertionError):
                    check()

    def test_paired_not_independent(self):
        order = pair.orders(0)
        self.assertEqual(order.count('AB'), order.count('BA'))
        self.assertEqual(order, pair.orders(0))
        self.assertNotEqual(order, pair.orders(1))
        rows = [{'order': o, 'A': {'n': a}, 'B': {'n': b}}
                for o, a, b in [('AB', 1, 2), ('BA', 10, 5), ('AB', 100, 200), ('BA', 11, 22)]]
        result = pair.summarize(rows, 'n')
        self.assertEqual(result['B_over_A']['median'], 2)
        self.assertEqual(result['by_order']['BA']['median'], 1.25)
        self.assertEqual(result['faster_pairs'], 1)

    def test_first_requires_real_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            for i, code in enumerate(["print('NOT_READY')", "pass"]):
                with self.assertRaises(AssertionError):
                    pair.first(stock, [sys.executable, '-IBS', '-c', code], Path(folder),
                               stock.environment(), 'oracle', str(i), [], None)


if __name__ == '__main__':
    unittest.main()
