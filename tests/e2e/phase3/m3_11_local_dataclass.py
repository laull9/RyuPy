# 普通函数每次执行独立装饰；闭包、注解、默认值及重入不共享运行时类。
from dataclasses import dataclass, field, fields, is_dataclass

log = []
def mark(n):
    log.append(n)
    return n

def make(n):
    @dataclass
    class Item:
        x: ...
        y: int = mark(n)
    def create(v):
        return Item(v)
    return Item, create

A, fa = make(1)
B, fb = make(2)
print(log, A is B, A.__qualname__, is_dataclass(A))
print(A.__annotations__["x"] is Ellipsis, A.__annotations__["y"] is int)
print([(f.name, f.type is int) for f in fields(A)])
a = fa(10)
b = fb(10)
print(type(a) is A, type(b) is B, a.y, b.y, a == b)
print(a, a == A(10, 1), A(10, y=7).y)
a.x = 30
a.extra = 4
print(a.x, a.extra, fa(10).x, log)
try:
    A()
except TypeError as exc:
    print(str(exc))

def bundle(factory):
    @dataclass
    class Bucket:
        value: list = field(default_factory=factory)
    return Bucket

C = bundle(list)
one, two = C(), C()
one.value.append(3)
print(one.value, two.value, one.value is two.value)

def nested():
    K, build = make(7)
    return [type(build(9)) is K, build(1).y]

D = bundle(nested)
print(D().value, log, type(fa(2)) is A)
error = ValueError("once")
def throwing():
    log.append(9)
    raise error

E = bundle(throwing)
try:
    E()
except ValueError as exc:
    print(exc is error, str(exc), log)
print(E([5]).value, log)
