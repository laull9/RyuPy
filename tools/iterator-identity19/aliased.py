# 比较类检查与实例检查，确认查询本身不消耗迭代器。
from collections import deque
from collections.abc import Iterable, Iterator
from itertools import chain, count, cycle as native_cycle, starmap

class UserCursor:
    def __init__(self):
        self.n = 40
    def __iter__(self):
        return self
    def __next__(self):
        self.n += 1
        return self.n

class NextOnly:
    def __next__(self):
        return 42

def inspect(label, obj):
    cls = type(obj)
    print(label, isinstance(obj, Iterator), issubclass(cls, Iterator),
          isinstance(obj, Iterable), issubclass(cls, Iterable), next(obj, None))

inspect("chain", chain([2]))
inspect("cycle", native_cycle([3]))
inspect("count", count(4))
inspect("starmap", starmap(pow, [(2, 3)]))
inspect("user", UserCursor())
inspect("next-only", NextOnly())
for obj in ([1], 7):
    cls = type(obj)
    print("control", isinstance(obj, Iterator), issubclass(cls, Iterator),
          isinstance(obj, Iterable), issubclass(cls, Iterable))

class cycle:
    pass

for label, obj in (("same-name", cycle()), ("native-iterable", deque([5]))):
    cls = type(obj)
    print(label, isinstance(obj, Iterator), issubclass(cls, Iterator),
          isinstance(obj, Iterable), issubclass(cls, Iterable))

native_type = type(native_cycle([0]))
print("distinct", native_type is not cycle, native_type.__name__, cycle.__name__)
c = native_cycle([0])
print("canonical", type(c) is native_cycle, c.__class__ is native_cycle,
      type(c).__name__, type(c).__module__)
