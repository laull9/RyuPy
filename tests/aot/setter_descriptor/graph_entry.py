# 原图对象：写入口、别名、旧视图可见性、缓存边界和删除错误。只用空图构造，不调用输入格式转换。
from networkx.classes.graph import Graph
from networkx.classes.digraph import DiGraph

g = Graph()
g.add_edge(1, 2, weight=4)
g.add_edge(2, 3, weight=8)
state = g.__dict__
a = g.adj
n = g.nodes
print(state is g.__dict__, g.adj is a, g.nodes is n, a[1][2]["weight"], a[2][3]["weight"])
g._adj = {5: {6: {}}}
print("adj" in state, "nodes" in state, g.adj is a, g.nodes is n, a[1][2]["weight"], g.adj[5][6])
g._node = {5: {}}
print("nodes" in state, "adj" in state, len(n), len(g.nodes))

d = DiGraph()
d.add_edge(3, 4, weight=17)
store = d.__dict__
adj, succ, pred = d.adj, d.succ, d.pred
print(DiGraph._adj is DiGraph._succ, d._succ is d._adj, d._succ[3][4] is d._pred[4][3])
new = {9: {8: {}}}
d._succ = new
print("adj" in store, "succ" in store, "pred" in store, d._adj is new, d._succ is new)
print(d.adj is adj, d.succ is succ, d.pred is pred, succ[3][4]["weight"])
d._adj = {}
print("adj" in store, "succ" in store, "pred" in store, d._succ is d._adj)
d._pred = {}
print("pred" in store, d.pred is pred, pred[4][3]["weight"])
try:
    del d._adj
except AttributeError as error:
    print(str(error), d._succ is d._adj)
store["_succ"] = None
print(d._succ is None, d._adj is None)
d._adj = new
print(d._succ is new, g.__dict__ is state)
