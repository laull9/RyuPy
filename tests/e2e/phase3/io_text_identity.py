# 以正常 UTF-8 控制台或重定向的 CPython 进程为准，运行目录必须是独立临时目录。
import gzip
import io
import os
import sys


class TextIOWrapper:
    pass


root = io.TextIOWrapper


def check(s):
    print(type(s) is root, s.__class__ is root, isinstance(s, root),
          isinstance(s, io.TextIOBase), isinstance(s, io.IOBase),
          issubclass(type(s), root), issubclass(type(s), io.TextIOBase),
          issubclass(type(s), io.IOBase), isinstance(s, io.BufferedIOBase))


for s in (sys.stdin, sys.stdout, sys.stderr):
    check(s)
for s in (io.BytesIO(), io.StringIO(), TextIOWrapper()):
    print(type(s) is root, isinstance(s, root), isinstance(s, io.TextIOBase))
for compressed in (False, True):
    name = "text-id.bin" if compressed else "text-id.gz"
    if compressed:
        f = gzip.open(name, "xt", encoding="utf-8")
    else:
        f = open(name, "x", encoding="utf-8")
    check(f)
    print(f.write("a中😀"))
    f.close()
    check(f)
    if compressed:
        f = gzip.open(name, "rt", encoding="utf-8")
    else:
        f = open(name, "r", encoding="utf-8")
    check(f)
    print(f.read())
    f.close()
    check(f)
    if compressed:
        with gzip.open(name, "rb") as raw:
            print(type(raw) is root, isinstance(raw, root), isinstance(raw, io.TextIOBase))
    os.remove(name)
io.TextIOWrapper = TextIOWrapper
try:
    check(sys.stdout)
    print(io.TextIOWrapper is TextIOWrapper, isinstance(sys.stdout, io.TextIOWrapper))
finally:
    io.TextIOWrapper = root
