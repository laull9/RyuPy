# 同一类的两个投影视图各按实例缓存，继承时仍使用各自的原始描述符。
from functools import cached_property

class Graph:
    def __init__(self):
        self.calls = []

    @cached_property
    def edges(self):
        """edge view"""
        self.calls.append("edges")
        return [self]

    @cached_property
    def out_edges(self):
        self.calls.append("out")
        return [self]

class Multi(Graph):
    pass

Graph.out_edges.__doc__ = Graph.edges.__doc__
print(Graph.edges.__doc__, Graph.out_edges.__doc__, Graph.out_edges.func.__doc__)
g = Multi()
h = Graph()
print(Multi.edges is Graph.edges, Graph.edges is Graph.out_edges)
print(Graph.edges.attrname, Graph.out_edges.attrname, isinstance(Graph.edges, cached_property))
print(g.edges is g.edges, g.edges is g.out_edges, g.edges is h.edges, g.calls, h.calls)
print(g.__dict__["edges"] is g.edges)
g.edges = None
print(g.edges, Graph.edges.__get__(g) is None)
del g.edges
print(g.edges is g.edges, g.calls)
g.__dict__["edges"] = 41
print(g.edges)
del g.__dict__["edges"]
print(g.edges is g.edges, g.calls)
print(Graph.edges.__get__(None, Graph) is Graph.edges)

class Retry:
    def __init__(self):
        self.n = 0

    @cached_property
    def test(self):
        self.n += 1
        if self.n == 1:
            raise ValueError("retry")
        return None

r = Retry()
try:
    print(r.test)
except ValueError:
    print("retry", r.n, "test" in r.__dict__)
print(r.test, r.test, r.n)

class Empty:
    __slots__ = ()

    @cached_property
    def count(self):
        print("unexpected")
        return 1

try:
    print(Empty().count)
except TypeError as exc:
    print(str(exc))

d = cached_property(Graph.edges.func)
try:
    d.__get__(g)
except TypeError as exc:
    print(str(exc))
d.__set_name__(Graph, "alias")
d.__set_name__(Multi, "alias")
try:
    d.__set_name__(Multi, "other")
except TypeError as exc:
    print(str(exc))
print(d.__get__(g) is g.alias, g.calls)

class Shadow:
    @cached_property
    def data(self):
        print("unexpected")
        return 0

s = Shadow()
s.data = 12
print(s.data, s.__dict__["data"])

class Replace:
    @cached_property
    def value(self):
        self.__dict__ = {"value": 100}
        return 200

obj = Replace()
old = obj.__dict__
print(obj.value, obj.value, old["value"])
