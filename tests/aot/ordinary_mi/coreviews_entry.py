# 搭配锁定原包的完整 networkx/classes/coreviews.py，独立导入确切文件，不执行包 __init__。
from coreviews import AtlasView, AdjacencyView, MultiAdjacencyView

values = {"a": {"b": {0: {"cost": 2}}}}
view = MultiAdjacencyView(values)
print(len(view), list(view))
print(type(view["a"]) is AdjacencyView, type(view["a"]["b"]) is AtlasView)
leaf = view["a"]["b"][0]
print(leaf is values["a"]["b"][0])
copy = view.copy()
leaf["cost"] = 7
print(copy["a"]["b"][0]["cost"], view["a"]["b"][0]["cost"])
try:
    view["a"]["missing"]
except KeyError:
    print("missing")

from coreviews import (
    UnionAdjacency, UnionAtlas, UnionMultiAdjacency, UnionMultiInner,
    FilterAdjacency, FilterAtlas, FilterMultiAdjacency, FilterMultiInner,
)

left = {"a": {"b": {0: {"cost": 3}}}}
right = {"a": {"b": {1: {"cost": 5}}}}
combined = UnionMultiAdjacency(left, right)
inner = combined["a"]
edges = inner["b"]
print(type(inner) is UnionMultiInner, type(edges) is UnionAtlas)
print(edges[0]["cost"], edges[1]["cost"])
print(UnionAdjacency(left, right)["a"]["b"] is left["a"]["b"])
clone = combined.copy()
right["a"]["b"][1]["cost"] = 9
print(clone["a"]["b"][1]["cost"], edges[1]["cost"])

def allow(node):
    return node != "hidden"

def allow_edge(src, dst):
    return src == "a" and dst == "b"

def allow_multi(src, dst, key):
    return allow_edge(src, dst) and key == 0

left["hidden"] = {}
left["a"]["b"][1] = {"cost": 13}
filtered = FilterMultiAdjacency(left, allow, allow_multi)
selected = filtered["a"]
edge = selected["b"]
print(type(selected) is FilterMultiInner, type(edge) is FilterAtlas)
print(list(filtered), list(selected), list(edge), edge[0]["cost"])
print(FilterAdjacency(left, allow, allow_edge)["a"]["b"] is left["a"]["b"])
for container, key in ((filtered, "hidden"), (edge, 1)):
    try:
        container[key]
    except KeyError:
        print("filtered")
