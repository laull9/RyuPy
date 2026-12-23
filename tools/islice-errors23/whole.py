from itertools import islice, cycle

class Cursor:
    def __init__(self, stopping):
        self.calls = 0
        self.stopping = stopping
    def __iter__(self):
        return self
    def __next__(self):
        self.calls += 1
        if self.calls == 1:
            if self.stopping:
                raise StopIteration("marker")
            raise ValueError("marker")
        return self.calls

def check(start, stopping):
    c = Cursor(stopping)
    s = islice(c, start, 4)
    try:
        next(s)
    except StopIteration as e:
        print("stop", repr(e.value))
    except ValueError as e:
        print("error", str(e))
    print(next(s, "END"), c.calls, next(c))

check(0, False)
check(1, False)
check(0, True)
check(1, True)

c = Cursor(True)
s = islice(c, 0, 4)
print(next(s, "first"), next(s, "END"), c.calls, next(c))

c = Cursor(True)
s = islice(c, 0, 4)
try:
    s.__next__()
except StopIteration as e:
    print("direct", repr(e.value))
print(next(s, "END"), c.calls, next(c))

c = Cursor(True)
right = iter([11, 12])
z = zip(islice(c, 0, 4), right)
try:
    next(z)
except StopIteration as e:
    print("zip", repr(e.value))
print(next(z, "END"), next(right), c.calls, next(c))

c = Cursor(False)
s = islice(c, 1, 4)
try:
    for v in s:
        print("unexpected", v)
except ValueError as e:
    print("loop", str(e))
print(next(s, "END"), c.calls, next(c))

r = iter(range(10))
print(list(islice(r, 1, 6, 2)), next(r))
r = iter(range(10))
print(list(islice(r, 5, 2, 3)), next(r))
c = Cursor(False)
s = cycle(c)
try:
    next(s)
except ValueError as e:
    print("cycle", str(e))
print(next(s), c.calls)
