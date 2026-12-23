# 使用真实局部名与声明时刻，类终结失败不得替换之前的绑定。
def declaration(annotation):
    Entry = "previous"
    yield Entry
    from typing import NamedTuple
    class Entry(NamedTuple):
        left: annotation
        right: int
    yield Entry

g = declaration(str)
print(next(g))
Entry = next(g)
print(Entry.__annotations__["left"] is str, Entry("n", 9))

def fail(annotation):
    Entry = "old"
    yield lambda: Entry
    from typing import NamedTuple
    class Entry(NamedTuple):
        item: annotation
    yield Entry

from typing import Union
bad = fail(Union)
see = next(bad)
print(see())
try:
    next(bad)
except TypeError as error:
    print(str(error))
print(next(bad, "stopped"), see())
good = fail(int)
read = next(good)
print(read(), next(good) is read(), see())

def invalid():
    yield 0
    from typing import NamedTuple as NT
    class Entry(NT):
        _invalid: int
    yield Entry

g = invalid()
print(next(g))
try:
    next(g)
except ValueError as error:
    print(str(error))
print(next(g, "closed"))

def unset():
    Entry = "untouched"
    yield lambda: Entry
    from typing import NamedTuple as NT
    class Entry(NT):
        item: missing_annotation
    yield Entry

unbound = unset()
snapshot = next(unbound)
try:
    next(unbound)
except NameError as exc:
    print(str(exc), snapshot())
