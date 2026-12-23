# 每次推进才执行定义；同一帧复用的是绑定 cell，不是类对象。
from dataclasses import dataclass

events = []
def decorate(cls):
    events.append(cls.__annotations__["y"] is int)
    return dataclass(cls)

def make(T):
    def create(x):
        return Item(x, 0)
    def stream():
        yield Item
        yield Item
    yield create
    for i in [0, 1]:
        @decorate
        class Item:
            x: ...
            y: T
        yield Item, create, stream(), (Item(k, 1) for k in [4])
    return Item

a = make(int)
b = make(str)
print(events)
fa = next(a)
fb = next(b)
print(events)
try:
    fa(1)
except NameError:
    print("unbound")
A, a1, sa, ga = next(a)
B, b1, sb, gb = next(b)
print(events, A is B, A.__qualname__, a1 is fa, b1 is fb)
print(next(sa) is A, next(sb) is B, type(fa(1)) is A, type(fb(1)) is B)
A2, a2, sa2, ga2 = next(a)
print(events, A is A2, a2 is fa, type(a1(1)) is A2)
print(next(sa) is A2, next(sb) is B, type(next(ga)) is A2, type(next(gb)) is B)
print(A(1, 2) == A2(1, 2), A2(1, 2).x)
b.close()
print(type(fb(2)) is B, events)
try:
    next(a)
except StopIteration as exc:
    print(exc.value is A2, type(fa(2)) is A2)
