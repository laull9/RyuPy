from networkx.classes.graph import Graph
from networkx.classes.digraph import DiGraph
from networkx.classes.multigraph import MultiGraph
from networkx.classes.multidigraph import MultiDiGraph
print(MultiDiGraph.__bases__ == (MultiGraph, DiGraph))
print(MultiDiGraph.__mro__ == (MultiDiGraph, MultiGraph, DiGraph, Graph, object))
g = MultiDiGraph()
print(isinstance(g, DiGraph), isinstance(g, MultiGraph), isinstance(g, Graph))
print(g.is_directed(), g.is_multigraph(), g._succ is g._adj)
print(g.add_edge(1, 2, weight=3), g.add_edge(1, 2, weight=7), g.add_edge(2, 1, weight=11))
print(g.new_edge_key(1, 2), g._pred[2][1] is g._succ[1][2])
print(g.adj[1][2][0]["weight"], g.pred[2][1][1]["weight"])
print(g.get_edge_data(2, 1, 0)["weight"])
print(sorted(g.nodes()), sorted(g.edges(keys=True)), sorted(g.in_edges(keys=True)))
print(sorted(g.edges(data="weight", keys=True)), sorted(g.in_edges(data="weight", keys=True)))
g.remove_edge(1, 2, 0)
print(g.new_edge_key(1, 2), sorted(g.edges(keys=True)))
