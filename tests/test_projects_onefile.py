"""原生单文件固定矩阵离线自检；合成数据不计为实际 AOT 用例。"""
import os
from pathlib import Path
import sys
import tempfile
import unittest

from run_projects_onefile import build_status, execution_status, relocate


def result(exit_code, failure=None):
    return {"exit": exit_code, "failure": failure}


class OnefileContractTests(unittest.TestCase):
    def test_compile_errors_do_not_hide_build_infrastructure(self):
        diagnostic = b"[E0100] Error: source not supported\n"
        self.assertEqual(build_status(result(1), diagnostic)[0], "unsupported")
        for outcome, stream in (
            (result(1, "timeout"), diagnostic),
            (result(2), diagnostic),
            (result(-9), diagnostic),
            (result(1), b"error: ILC failure\n"),
            (result(1), diagnostic + b"error: ILC failure\n"),
            (result(1), diagnostic + "已生成 /tmp/foo".encode()),
        ):
            with self.subTest(outcome=outcome, stream=stream):
                self.assertEqual(build_status(outcome, stream)[0], "build-error")

    def test_original_bytes_and_success_required(self):
        cp = (b"exact\r\n", b"SyntaxWarning: existing\nmessage\n")
        self.assertEqual(execution_status(result(0), cp, (b"exact\r\n", b"message\n")), "native")
        self.assertEqual(execution_status(result(0), cp, (b"exact\n", cp[1])), "output-mismatch")
        self.assertEqual(execution_status(result(0), cp, (cp[0], b"SyntaxWarning: new\nmessage\n")),
                         "output-mismatch")
        self.assertEqual(execution_status(result(1), cp, cp), "runtime-error")
        self.assertEqual(execution_status(result(-9), cp, cp), "runtime-infrastructure-error")
        self.assertEqual(execution_status(result(0, "stream-limit"), cp, cp), "runtime-infrastructure-error")

    @unittest.skipUnless(sys.platform == "linux" and Path("/bin/sh").is_file(), "Linux 搬迁进程合同")
    def test_only_the_relocated_executable_can_start(self):
        # 使用简单合成进程检查删除输入和运行环境；真实 ELF 只由线上产品门验收。
        with tempfile.TemporaryDirectory() as temp:
            case = Path(temp)
            source = case / "original"
            source.mkdir()
            access = source / "marker"
            access.touch()
            binary = source / "app"
            binary.write_text(f"""#!/bin/sh
test ! -e '{access}' || exit 7
test -z "${{RYUPY_TEST_SENTINEL+x}}" || exit 8
test -z "${{PYTHONPATH+x}}" || exit 9
test -d "$TMPDIR" || exit 10
printf 'moved\\n'
""")
            binary.chmod(0o755)
            evidence = case / "evidence"
            evidence.mkdir()
            from unittest.mock import patch
            with patch.dict(os.environ, {"RYUPY_TEST_SENTINEL": "bad", "PYTHONPATH": "bad"}):
                process, output = relocate(binary, source, evidence)
            self.assertEqual(process["exit"], 0)
            self.assertEqual(output, (b"moved\n", b""))
            self.assertFalse(source.exists())
            self.assertEqual([p.name for p in (case / "搬迁 product").iterdir()], ["app"])


if __name__ == "__main__":
    unittest.main()
