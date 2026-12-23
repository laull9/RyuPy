"""隔离对照：带身份的 int 直接子类，使用真实 CPython 生成双版本结果。"""
import operator
import sys

assert __debug__ and sys.implementation.name == "cpython"
assert sys.version_info[:3] in ((3, 9, 25), (3, 12, 13))
print(".".join(map(str, sys.version_info[:3])))
root = int


class First(root):
    pass


class Second(root):
    pass


events = []


class int:
    def __index__(self):
        events.append("fake")
        return 5


class Host:
    def __hash__(self):
        events.append("host")
        return item


def error(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except TypeError as e:
        print(str(e))
    else:
        raise AssertionError(fn)


for number in (-2**90, -2**63-1, -2**63, -6, -5, -1, 0, 1, 256, 257,
               2**61-1, 2**61+3, 2**63-1, 2**63, 2**90):
    for shape in (First, Second):
        events.clear()
        item = shape(number)
        converted = root(item)
        idx = operator.index(item)
        other = root.__index__(item)
        slots = {item: 0}
        slots[number] = 1
        assert len(slots) == 1 and next(iter(slots)) is item
        assert Host().__hash__() is item and type(converted) is root
        assert shape(item) is not item and root.__new__(shape, item) is not item
        print(shape.__name__, converted, hash(item), hash(Host()), bool(item),
              idx is item, type(idx) is root, idx is operator.index(item),
              other is root.__index__(item), converted is root(item))
        assert events == ["host", "host"]

for x in (True, False):
    print(root.__int__(x), root.__index__(x), root.__hash__(x), operator.index(x) is x)
for method in (root.__int__, root.__index__, root.__hash__):
    for arg in (int, int(), None, 3.5, First, bool):
        error(method, arg)
    error(method)
    error(method, 1, 2)
    error(method, 1, k=2)
error(root.__new__)
for target in (bool, int, int(), False, First(0)):
    error(root.__new__, target, 2)
assert "fake" not in events
print(First("100", Second(3)), root.__new__(Second, "fe", base=16))
