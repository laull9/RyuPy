"""Linux 发布审计应区分真实源码计划和共享库，不能因同一前缀吞掉损坏库。"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from support import audit_elf_paths


@unittest.skipUnless(shutil.which('readelf'), '需要 readelf')
class ElfAuditTests(unittest.TestCase):
    def test_only_compiler_plan_is_metadata(self):
        plan = b'{"schema_version":1,"policy":"catalog-only","modules":{"__main__":{}}}'
        with tempfile.TemporaryDirectory(prefix='ryupy-elf-audit-') as tmp:
            root = Path(tmp)
            data = root / 'internal'
            data.mkdir()
            (data / 'entry.source-plan.json').write_bytes(plan)
            audit_elf_paths(root)
            for name in ('libbad.so', 'libbad.so.1', 'libbad.so.json', 'other.source'):
                with self.subTest(name=name):
                    bad = data / name
                    bad.write_bytes(plan)
                    with self.assertRaises(subprocess.CalledProcessError):
                        audit_elf_paths(root)
                    bad.unlink()
            for invalid in (b'{}', b'\x7fELF'):
                with self.subTest(invalid=invalid):
                    (data / 'entry.source-plan.json').write_bytes(invalid)
                    with self.assertRaises(ValueError):
                        audit_elf_paths(root)


if __name__ == '__main__':
    unittest.main()
