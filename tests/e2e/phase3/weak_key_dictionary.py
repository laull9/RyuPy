# 原生弱键缓存：检查等价但不同的键、非弱引用键、取值和真流的身份。
import sys
import io
from weakref import WeakKeyDictionary


class Key:
    def __init__(self, n):
        self.n = n

    def __hash__(self):
        return 3

    def __eq__(self, other):
        return self.n == other.n


class NoHash:
    def __eq__(self, other):
        return True


class NoWeak:
    __slots__ = ()


d = WeakKeyDictionary()
print(type(d) is WeakKeyDictionary, isinstance(d, WeakKeyDictionary), d.__class__ is WeakKeyDictionary)
a, b, c = Key(1), Key(1), Key(2)
print(len(d), bool(d), d.get(a), d.get(key=b, default=9))
d[a] = 1
d[b] = 2
d[c] = None
print(len(d), bool(d), a in d, b in d, d[a], d[b], d.get(c, 9))
del d[b]
print(a in d, c in d)
try:
    print(d[a])
except KeyError as exc:
    print(exc.args[0]() is a)
del d[c]
stream = sys.stdout
d[stream] = stream
other = io.StringIO()
d[other] = a
print(d.get(sys.stdout) is stream, d.get(other) is a, len(d))
d.clear()
print(len(d), bool(d))
for bad in [None, 1, "a", [], {}, object(), NoWeak()]:
    print(bad in d)
    try:
        d.get(bad)
    except TypeError as exc:
        print(str(exc))
try:
    d[NoHash()] = 1
except TypeError as exc:
    print(str(exc))
try:
    hash(d)
except TypeError as exc:
    print(str(exc))


class Reenter:
    def __hash__(self):
        return 2

    def __eq__(self, other):
        print("compared")
        d.clear()
        return True


key = Reenter()
d[key] = 1
print(d.get(key, "missing"), len(d))


class Fail:
    def __hash__(self):
        raise ValueError("hash failed")


try:
    d.get(Fail())
except ValueError as exc:
    print(str(exc), len(d))
