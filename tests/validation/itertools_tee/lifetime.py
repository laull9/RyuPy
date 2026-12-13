# CPython 3.12.13 单向缓冲段和丢弃慢游标的可观察边界；非公开弱引用 API 的原生验收。
from weakref import ref
from itertools import tee
class Node:
    pass
class Stream:
    def __iter__(self):
        return self
    def __next__(self):
        return Node()

fast, slow = tee(Stream())
head = ref(next(fast))
for i in range(200):
    next(fast)
for i in range(57):
    next(slow)
print(head() is not None)
next(slow)
print(head() is None)
current = ref(next(fast))
for i in range(113):
    next(fast)
print(current() is not None)
del slow
print(current() is None)
