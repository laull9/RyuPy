# 物理 MRO 和 io 的 ABC 祖先是独立的。这里不创建 TextIOWrapper 子类。
import io
import sys


wrapper = io.TextIOWrapper
text = wrapper.__base__
binary = io.BytesIO.__base__
base = text.__base__
classes = (wrapper, io.StringIO, io.BytesIO, text, binary, base,
           io.TextIOBase, io.BufferedIOBase, io.IOBase, object)


def relations(child, test):
    bits = ""
    for parent in classes:
        bits += "1" if test(child, parent) else "0"
    return bits


for cls in classes:
    print(cls.__name__, relations(cls, issubclass))
    if cls is object:
        continue
    physical = cls.__mro__
    assert physical is cls.__mro__ and cls.__bases__ is cls.__bases__
    assert physical[0] is cls and physical[1] is cls.__base__ and cls.__base__ is cls.__bases__[0]
    fresh = cls.mro()
    assert fresh is not cls.mro() and tuple(fresh) == physical
    fresh.clear()
    assert len(cls.__mro__) >= 2
    for parent in physical:
        print(parent.__name__)


class TextIOWrapper:
    pass


for value in (sys.stdout, io.StringIO(), io.BytesIO(), TextIOWrapper(), None):
    print(relations(value, isinstance))
assert not issubclass(TextIOWrapper, wrapper)
assert wrapper.__base__ is not io.TextIOBase and base is not io.IOBase
assert wrapper.__base__ is io.StringIO.__base__
assert io.TextIOBase.__bases__[1] is io.IOBase
alias = io.TextIOBase
try:
    io.TextIOBase = TextIOWrapper
    print(issubclass(wrapper, alias), issubclass(wrapper, io.TextIOBase), wrapper.__base__ is text)
finally:
    io.TextIOBase = alias
