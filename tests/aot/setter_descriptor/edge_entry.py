# 全文 reportviews 的附加消费。普通独立根的七个固定槽、继承后的新增槽和 ABC 双基均取自上游。
from networkx.classes.graph import Graph
from networkx.classes.digraph import DiGraph
from networkx.classes.reportviews import OutMultiEdgeDataView

g = Graph()
g.add_edge(1, 2, cost=13)
edges = g.edges
data = edges(data=True)
print(edges[1, 2]["cost"], edges[1, 2] is edges[2, 1], data._viewer is edges)
print(data._adjdict is g._adj, hasattr(data, "__dict__"), data._default, data._data)
print((1, 2, {"cost": 13}) in data)
d = DiGraph()
d.add_edge(3, 4, cost=7)
forward = d.out_edges
backward = d.in_edges
print(forward[3, 4] is backward[3, 4], (3, 4) in backward, (4, 3) in forward)
print((3, 4, 7) in forward(data="cost"), hasattr(forward, "__dict__"))

# 仅验证派生布局和本地键；不是 MultiDiGraph 的构造或算法证明。
class Parallel:
    def __init__(self):
        self._adjdict = {5: {6: {9: {"cost": 11}}}}

viewer = Parallel()
multi = OutMultiEdgeDataView(viewer, data=True, keys=True)
print(multi.keys, multi._viewer is viewer, multi._adjdict is viewer._adjdict, hasattr(multi, "__dict__"))
del multi.keys
print(hasattr(multi, "keys"), multi._data)
multi.keys = False
print(multi.keys, multi._viewer is viewer)
try:
    multi.extra = 1
except AttributeError:
    print("no arbitrary field")
