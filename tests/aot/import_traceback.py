"""Linux x64 导入错误帧：固定 CPython 对照，同一源码构建一次，分别验证 JIT 或搬迁后的 AOT。"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from aot_layout import reported_aot

ENTRY = """import sys
action = sys.argv[1]
if action == 'missing':
    import absent_ryupy_trace_probe
elif action == 'name':
    from sys import absent_ryupy_trace_export
elif action == 'nested':
    import middle
elif action == 'reraise':
    try:
        import middle
    except ModuleNotFoundError:
        raise
elif action == 'chain':
    try:
        raise ValueError("prior")
    except ValueError:
        import absent_ryupy_trace_probe
elif action == 'body':
    import raising
elif action == 'exit':
    sys.exit(7)
"""
SOURCES = {
    'entry.py': ENTRY,
    'middle.py': 'import leaf\n',
    'leaf.py': 'import absent_ryupy_trace_probe\n',
    'raising.py': 'def fail():\n    raise ImportError("from-body")\nfail()\n',
}
CASES = ('missing', 'name', 'nested', 'reraise', 'chain', 'body', 'exit')


def run(args, cwd, timeout=30):
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME')}
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=timeout)


def trace(result):
    # 比较所有帧与异常链，仅消除来源绝对路径、CP源码摘录与sys的未知位置后缀。
    lines = []
    for line in result.stderr.decode().splitlines():
        match = re.fullmatch(r'  File "([^"]+)", line (\d+), in (.+)', line)
        if match:
            lines.append((Path(match[1]).name, int(match[2]), match[3]))
        elif line.strip() and not line.startswith('    '):
            lines.append(line.removesuffix(' (unknown location)'))
    return result.returncode, result.stdout, lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cli', type=Path)
    parser.add_argument('--aot', action='store_true')
    options = parser.parse_args()
    pinned = (Path(__file__).resolve().parents[1] / 'pinned-python.txt').read_text().strip()
    assert sys.implementation.name == 'cpython' and sys.version.split()[0] == pinned
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = root / 'src'
        src.mkdir()
        for name, text in SOURCES.items():
            (src / name).write_text(text)
        entry = src / 'entry.py'
        expected = {case: trace(run([sys.executable, '-BS', entry, case], root)) for case in CASES}
        out = root / 'out'
        out.mkdir()
        cmd = [options.cli.resolve(), 'build', entry, '-o', out]
        build = run(cmd + (['--aot'] if options.aot else []), root, timeout=900)
        if build.returncode:
            raise RuntimeError(build.stderr.decode())
        app = out / 'entry'
        if options.aot:
            layout = reported_aot(build.stderr, out, entry.stem, 'linux-x64')
            app = layout.dist.rename(root / 'relocated') / layout.native.name
            src.rename(root / 'hidden-source')
            out.rename(root / 'hidden-build')
        for case in CASES:
            actual = trace(run([app, case], root))
            assert expected[case][0] == (7 if case == 'exit' else 1)
            assert actual == expected[case], (case, actual, expected[case])
            print(case, 'ok')


if __name__ == '__main__':
    main()
