"""原生异常构造窄门：无 provider，不计入整包兼容率。"""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

TOOLS = runpy.run_path(str(Path(__file__).with_name("any_all_gate.py")))
require = TOOLS["require"]
EXPECTED = "333be12bc6c93a4589012533a1d242559e106a9dbddd4fed7e5bb22046e24073"


def unsupported(args):
    # 专有异常协议此处只验证明确拒绝，不计作兼容。
    for label, expr in (
        ("errno", 'OSError(2, mark("missing"))'),
        ("syntax", 'SyntaxError("msg", mark(("file", 1, 2, "line")))'),
        ("unicode", 'UnicodeDecodeError("utf8", b"x", 0, 1, mark("reason"))'),
    ):
        with tempfile.TemporaryDirectory() as folder:
            entry = Path(folder) / (label + ".py")
            entry.write_text('def mark(x):\n    print("observed")\n    return x\n' + expr + '\n')
            result = subprocess.run([args.cli, "--native", "run", entry], cwd=folder,
                                    capture_output=True, timeout=180)
            (args.evidence / (label + ".stderr")).write_bytes(result.stderr)
            (args.evidence / (label + ".stdout")).write_bytes(result.stdout)
            require(result.returncode == 1 and result.stdout == b"observed\n"
                    and b"NotImplementedError:" in result.stderr, (label, result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--mode", choices=("jit", "onefile"), required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    options = parser.parse_args()
    require(sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13)
            and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode, "use CPython 3.12.13 -IBS")
    options.cli = options.cli.resolve(strict=True)
    options.evidence.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        TOOLS["case"](Path(temp), "phase3/exception_call_bindings.py", EXPECTED, options)
    if options.mode == "jit":
        unsupported(options)
