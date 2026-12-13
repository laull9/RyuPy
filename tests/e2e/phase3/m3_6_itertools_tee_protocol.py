# 3.12：非零时对原对象和其返回的迭代器各调用一次 iter；不查找 __copy__。
from itertools import tee

events = []

class Count:
    def __index__(self):
        events.append('count')
        return 2

class First:
    def __iter__(self):
        events.append('outer')
        return Second()

class Second:
    def __iter__(self):
        events.append('inner')
        return iter([10, 11])
    def __next__(self):
        raise AssertionError("wrong iterator")
    def __copy__(self):
        raise AssertionError("copy")

print(tee(First(), 0), tee(None, False), events)
a, b = tee(First(), Count())
print(events, next(b), list(a), list(b))
for args in [(), ([], 3, 4), (None, -1), (None, 1.5), ([], 2**80), ([], -2**80)]:
    try:
        tee(*args)
    except (TypeError, ValueError, OverflowError) as error:
        print(type(error).__name__, str(error))
try:
    tee([], n=1)
except TypeError as error:
    print(str(error))

class Broken:
    def __index__(self):
        events.append('bad')
        return '2'

try:
    tee(First(), Broken())
except TypeError as error:
    print(str(error), events)

class Probe:
    def __init__(self):
        self.calls = 0
    def __iter__(self):
        events.append('iter')
        return self
    def __next__(self):
        self.calls += 1
        if self.calls == 1:
            raise ValueError('recover')
        if self.calls == 3:
            raise StopIteration('transient')
        if self.calls == 5:
            return next(other)
        return self.calls

probe = Probe()
main, other = tee(probe, True + 1)
print(events, probe.calls)
try:
    next(main)
except ValueError as error:
    print(str(error), probe.calls)
print(next(other), next(main), probe.calls)
try:
    next(main)
except StopIteration as error:
    print(error.value, probe.calls)
print(next(other), next(main), probe.calls)
try:
    next(main)
except RuntimeError as error:
    print(str(error), probe.calls)
print(next(main), next(other), probe.calls)
