"""只在独立 CP 参考进程跟踪真实上游函数；不修改其源码和对象。"""
from collections import Counter
from pathlib import Path
import runpy
import sys
import typing

root = Path.cwd()
sys.path.insert(0, str(root))
import click
import click._compat as compat

watch = {fn.__code__: fn.__qualname__ for fn in (
    typing.cast, click.echo, click.Command.main, click.Command.invoke,
    click.Context.invoke, compat.is_ascii_encoding)}
for cls in (compat._NonClosingTextIOWrapper, compat._FixupStream):
    for fn in vars(cls).values():
        if hasattr(fn, "__code__"):
            watch[fn.__code__] = fn.__qualname__
key = sys.argv[1]
target = root / (key + ".py")
counts = Counter()


def monitor(frame, event, arg):
    if event != "call":
        return
    code = frame.f_code
    if any(code is candidate for candidate in watch):
        counts[Path(code.co_filename).name, watch[code], code.co_firstlineno] += 1
    if code.co_filename == str(target):
        counts[target.name, code.co_qualname, code.co_firstlineno] += 1


sys.setprofile(monitor)
try:
    runpy.run_path(str(target), run_name="__main__")
finally:
    sys.setprofile(None)
for row, count in sorted(counts.items()):
    print(*row, count, file=sys.stderr)
