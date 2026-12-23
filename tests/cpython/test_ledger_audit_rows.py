"""固定 ledger 摘要：仅展示已复核标签，未知值不得出现在可上传的证据中。"""
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from ledger_audit_rows import summarize_rows
from stock_module_namespaces import save_evidence


def sample():
    row = dict(phase='runtime', origin='call_carrier_glue', qualname='<module>', first_line=1,
               file='/private/root/ryupy_compiled/__main__.py', calls=2, function='private')
    frames = [
        row, dict(row, file='/private/elsewhere/ryupy_compiled/__main__.py'),
        dict(row, origin='private_future_origin'), dict(row, qualname='private_business_name'),
        dict(row, phase='startup', origin='python', file='<frozen importlib._bootstrap>',
             qualname='_find_and_load', first_line=1349, calls=1),
    ]
    return dict(state='closed', python_library='/private/root/lib/libpython3.12.so', cil_import_policy={},
                execution_audit=dict(complete=False, startup_complete=False, hook_installed=True, finalized=True,
                                     dropped_frames=0, coverage_failures=0, frames=frames,
                                     startup_frames=1, runtime_frames=8, shutdown_frames=0))


class LedgerRows(unittest.TestCase):
    def test_redaction_and_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, host = Path(tmp), sample()
            report = folder / 'raw'
            raw = json.dumps(host).encode()
            report.write_bytes(raw)
            proc = SimpleNamespace(returncode=0, stdout=b'', stderr=b'')
            for enabled in (False, True):
                save_evidence(folder, 'test', {}, host, report, proc, proc, None, audit_rows=enabled)
                text = (folder / 'test.json').read_text()
                self.assertNotIn('private', text)
                data = json.loads(text)
                self.assertEqual(data['host_sha256'], hashlib.sha256(raw).hexdigest())
                self.assertEqual(data['calls_by_origin']['runtime']['unknown'], 2)
                self.assertEqual('audit_row_summary' in data, enabled)
            result = data['audit_row_summary']
            self.assertFalse(result['authoritative'])
            self.assertEqual(result['unknown_label_calls'], 6)
            self.assertEqual(result['phase_calls'], dict(startup=1, runtime=8, shutdown=0))
            clean, other, origin, name, frozen = result['rows']
            self.assertEqual(clean['filename'], 'ryupy_compiled/__main__.py')
            self.assertEqual((other['filename'], other['qualname'], origin['origin'], name['qualname']),
                             ('unknown',) * 4)
            self.assertEqual((frozen['qualname'], frozen['first_line'], frozen['count']), ('_find_and_load', 1349, 1))
            report.write_bytes(b'{}')
            with self.assertRaises(ValueError):
                save_evidence(folder, 'bad', {}, host, report, proc, proc, None, audit_rows=True)

    def test_unreconciled(self):
        for edit in (dict(phase='private'), dict(calls=True), dict(calls=0), dict(calls=5), dict(first_line='private')):
            host = sample()
            host['execution_audit']['frames'][0].update(edit)
            with self.assertRaises(ValueError):
                summarize_rows(host)


if __name__ == '__main__':
    unittest.main()
