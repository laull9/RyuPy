# 普通、空和无限输入，用户 __iter__/__next__、异常传播与缓存身份。
from itertools import cycle, count, islice

class Intermittent:
    def __init__(self):
        self.calls = 0
        self.obj = [8]
    def __iter__(self):
        print("iter")
        return self
    def __next__(self):
        self.calls += 1
        if self.calls == 1:
            return self.obj
        if self.calls == 2:
            raise ValueError("temporary")
        if self.calls == 3:
            return None
        if self.calls == 4:
            raise StopIteration(91)
        return 99

print(list(islice(cycle("ab"), 7)))
print(list(islice(cycle(count(7)), 4)))
sentinel = []
empty = cycle([])
print(next(empty, sentinel) is sentinel, next(empty, sentinel) is sentinel)
s = Intermittent()
c = cycle(s)
print(s.calls, iter(c) is c)
a = next(c)
print(a is s.obj, s.calls)
a.append(9)
try:
    next(c)
except ValueError as err:
    print(str(err), s.calls)
print(next(c) is None)
print(next(c) is a, a, next(c) is None, next(c) is a, s.calls)
print(next(s), s.calls)
try:
    cycle()
except TypeError as err:
    print(str(err))
try:
    cycle([1], [2])
except TypeError as err:
    print(str(err))
try:
    cycle(iterable=[1])
except TypeError as err:
    print(str(err))
