# 局部导入别名、跨帧隔离和真实注解；首次恢复才执行类定义。
events = []
def create(seed):
    events.append(seed)
    from typing import NamedTuple as Base, Any
    class Item(Base):
        node: Any
        indents: list
        last: bool
    yield Item
    p = Item(seed, [], True)
    yield p
    yield Item

g = create(1)
h = create(2)
print(events)
a = next(g)
b = next(h)
print(events)
print(a is b, a.__name__, a.__qualname__, a.__module__, issubclass(a, tuple))
from typing import Any
print(a.__annotations__["node"] is Any)
p = next(g)
q = next(h)
print(type(p) is a, type(p) is b, p.node, repr(p), p.last)
print(type(q) is b, p == q, q[1] is q.indents, next(g) is a)
try:
    p.node = 3
except AttributeError:
    print("immutable")

print(a._fields, a.__annotations__["last"] is bool, a.__annotations__["indents"] is list)
print(a(1, [], True) == p, p == (1, [], True), p._replace(node=3).node)
try:
    a(node=1, last=False)
except TypeError:
    print("missing field")
