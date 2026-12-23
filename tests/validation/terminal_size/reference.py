"""CPython only. Fresh process per case, no replacement of the low-level OS call."""
import io
import os
import shutil
import sys


class Descriptor:
    def __init__(self, mode):
        self.mode = mode

    def fileno(self):
        trace.append("fd")
        if self.mode == "closed":
            # 真实已关闭的文件描述符对象。
            with open(os.devnull, "wb") as file:
                pass
            return file.fileno()
        if self.mode == "oserror":
            return io.StringIO().fileno()
        if self.mode == "trap":
            raise RuntimeError("wrong stream")
        return {"stdin": 0, "bad": "x", "huge": 1 << 40, "negative": -1}.get(self.mode, 1)


class Environment:
    def __getitem__(self, key):
        trace.append(key)
        if mode == "env-value":
            raise ValueError
        if mode == "env-type":
            return None
        if mode == "env-error":
            raise RuntimeError
        if mode == "env-rebind":
            os.environ = {"LINES": "61"}
            return "123"
        return "0" if key == "COLUMNS" else "39"


class Feed:
    def __init__(self):
        self.rows = iter((0, 39))

    def __iter__(self):
        return self

    def __next__(self):
        trace.append("next")
        return next(self.rows)


mode, version = sys.argv[1:]
expected = {"39": (3, 9, 25), "312": (3, 12, 13)}[version]
assert sys.implementation.name == "cpython" and sys.version_info[:3] == expected
trace = []
old_stdout, old_dunder, old_env = sys.stdout, sys.__stdout__, os.environ
try:
    if mode.startswith("env-"):
        os.environ = Environment()
    sys.stdout = Descriptor("trap")
    if mode != "natural":
        sys.__stdout__ = {"missing": object(), "none": None}.get(mode, Descriptor(mode))
    if mode == "absent":
        # 独立子进程，仅验证模块缺少此入口时 fileno 不应被求值。
        del os.get_terminal_size
    fallback = {"short": (91,), "long": (4, 5, 6), "zero": (0, 0), "invalid": None,
                "nonint": ("other", False), "stream": Feed()}.get(mode, (91, 37))
    if mode == "raw":
        size = os.get_terminal_size()
    elif mode == "default":
        size = shutil.get_terminal_size()
    else:
        size = shutil.get_terminal_size(fallback=fallback)
    assert type(size) is os.terminal_size and isinstance(size, tuple)
    assert len(size) == 2 and tuple(size) == (size.columns, size.lines)
    result = f"{size.columns!r},{size.lines!r}"
except (TypeError, OSError, ValueError, OverflowError, RuntimeError) as error:
    result = type(error).__name__
    if mode == "raw":
        result += ":" + str(error.errno)
finally:
    sys.stdout, sys.__stdout__, os.environ = old_stdout, old_dunder, old_env
print(result + "|" + "/".join(trace), file=sys.stderr)
