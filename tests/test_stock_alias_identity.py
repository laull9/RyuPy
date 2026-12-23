"""机械拒绝反例；真实目录和动态装载证据由独立 alias 任务产生。"""
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from project_gate_contract import GateError
from stock_alias_identity import ALIAS, SONAME, closure, inventory, pair, sha256, write_json


class Controls(unittest.TestCase):
    def test_closed_pair(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d).resolve()
            a, v = folder/ALIAS, folder/SONAME
            for path in (a, v):
                path.write_bytes(b'payload')
                path.chmod(0o755)
            sha = sha256(v)
            pair(folder, sha, False)
            with self.assertRaises(GateError):
                pair(folder, sha, True)
            a.write_bytes(b'badfile')
            with self.assertRaises(GateError):
                pair(folder, sha, False)
            a.unlink()
            a.symlink_to(SONAME)
            with self.assertRaises(GateError):
                pair(folder, sha, True)
            a.unlink()
            os.link(v, a, follow_symlinks=False)
            pair(folder, sha, True)
            with self.assertRaises(GateError):
                pair(folder, sha, False)
            with self.assertRaises(GateError):
                pair(folder, '0'*64, True)
            a.chmod(0o777)
            with self.assertRaises(GateError):
                pair(folder, sha, True)
            a.chmod(0o755)
            os.link(v, folder/'third')
            with self.assertRaises(GateError):
                pair(folder, sha, True)

    @patch('stock_alias_identity.output')
    @patch('stock_alias_identity.dependencies')
    def test_exact_names(self, edges, table):
        proof = dict(libraries=['python/lib/libpython3.so', 'libryupy_cpython.so'])
        binary = Path('entry')
        edges.return_value = [SONAME]
        table.return_value = f'(SONAME) Library soname: [{SONAME}]'
        closure(binary, proof)
        for bad in [[], [SONAME, ALIAS], [SONAME, '../lib.so'], [ALIAS], ['libpython3.13.so.1.0']]:
            edges.return_value = bad
            with self.assertRaises(GateError):
                closure(binary, proof)
        edges.return_value = [SONAME]
        table.return_value = f'(SONAME) Library soname: [{ALIAS}]'
        with self.assertRaises(GateError):
            closure(binary, proof)

    def test_license_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            binary = root/'dist'/'entry'
            original = {}
            for name in ['entry', 'internal/python/licenses/LICENSE.cpython.txt',
                         'internal/python/license-sources.json', 'internal/python/distribution-source.json',
                         'internal/ThirdPartyNotices.sqlite3.txt']:
                path = binary.parent/name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(b'license')
                original[name] = dict(path=name, sha256=sha256(path))
            write_json(root/'files.json', original)
            inventory(binary, root)
            path.write_bytes(b'changed')
            with self.assertRaises(GateError):
                inventory(binary, root)
            path.unlink()
            with self.assertRaises(GateError):
                inventory(binary, root)


if __name__ == '__main__':
    unittest.main()
