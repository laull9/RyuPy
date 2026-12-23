"""每个目标宿主分别核对本机 CPython 的完整 errno 正反表及负例；不拿一个平台的表替代另一个。"""
import argparse
import errno
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/e2e/phase3/m3_7_errno.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--aot", action="store_true", help="另测随包 NativeAOT，不用 JIT 替代")
    args = parser.parse_args()
    pinned = (ROOT / "tests/pinned-python.txt").read_text().strip()
    if sys.implementation.name != "cpython" or sys.version.split()[0] != pinned:
        raise RuntimeError(f"请用本机固定 CPython {pinned} 执行")
    reference = {name for name, value in vars(errno).items() if type(value) is int}
    # 两边取并集，以发现多导出的异平台常量；值、别名和逆表顺序只由 CPython 决定。
    source = (ROOT / "runtime/RyuPy.Runtime/PyErrno.cs").read_text(encoding="utf8")
    symbols = set(re.findall(r'Add\("([A-Z0-9_]+)"', source))
    names = sorted(reference | symbols | {"ENOTCAPABLE", "E_UNKNOWN_RYUPY_TEST"})
    with tempfile.TemporaryDirectory() as work:
        entry = Path(work) / "probe.py"
        probe = f"import errno\nfor key in {names!r}:\n    print(key, getattr(errno, key, None))\n"
        entry.write_text(probe + FIXTURE.read_text(encoding="utf8"), encoding="utf8")
        expected = subprocess.run([sys.executable, "-IS", entry], cwd=work, check=True,
                                  capture_output=True, timeout=30)
        cli = args.cli.resolve(strict=True)
        if args.aot:
            output = Path(work) / "product"
            built = subprocess.run([cli, "--native", "build", entry, "--aot", "-o", output],
                                   cwd=work, capture_output=True, timeout=360)
            if built.returncode:
                raise AssertionError((built.returncode, built.stdout, built.stderr))
            native = output / "probe.dist" / ("probe.exe" if sys.platform == "win32" else "probe")
            if native.is_symlink() or not native.is_file():
                raise AssertionError(f"缺本轮原生入口：{native}")
            entry.unlink()
            command = [native]
        else:
            command = [cli, "--native", "run", entry]
        actual = subprocess.run(command, cwd=work, capture_output=True, timeout=120)
        if actual.returncode or actual.stderr != expected.stderr or actual.stdout != expected.stdout:
            for i, (a, b) in enumerate(zip(actual.stdout.splitlines(), expected.stdout.splitlines())):
                if a != b:
                    raise AssertionError(f"第 {i + 1} 行，实际={a!r}，预期={b!r}")
            raise AssertionError((actual.returncode, actual.stderr, len(actual.stdout), len(expected.stdout)))
    print(sys.platform, "NativeAOT" if args.aot else "JIT",
          len(reference), "symbols", len(errno.errorcode), "codes: ok")


if __name__ == "__main__":
    main()
