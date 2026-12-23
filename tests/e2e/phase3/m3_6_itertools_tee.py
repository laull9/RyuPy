# tee 共享原迭代器，滞后别名、顺序、扁平递归和常用错位配对。
from itertools import tee, _tee, chain
from copy import copy

source = iter(range(8))
a, b = tee(source)
print(type(a) is _tee, a.__class__ is _tee, iter(a) is a, isinstance(a, _tee))
print(next(source), next(a), next(a), next(b), next(source))
c, d = tee(b)
e, = tee(c, 1)
f = copy(e)
print(b is c, c is d, e is c, e is f)
print(next(c), next(d), list(a), list(e), list(f), list(b), list(c), list(d))

original = []
x, y = tee([original, None, "tail"])
next(x).append(1)
print(next(y) is original, original)
print(list(x), list(y))
outer = range(230)
current, lag = tee(outer)
for i in range(4096):
    current, = tee(current, 1)
print(sum(current), next(lag), sum(lag))

def neighbors(values, cyclic):
    left, right = tee(values)
    start = next(right, None)
    if cyclic:
        return zip(left, chain(right, (start,)))
    return zip(left, right)

for size in (0, 1, 2, 58, 115):
    for wrap in (True, False):
        pairs = list(neighbors(range(size), wrap))
        print(size, wrap, len(pairs), pairs[-1:])
