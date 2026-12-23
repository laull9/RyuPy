# 精确冻结集：直接、保存、根描述符、短路和不可变性，不依赖第三方包。
f = frozenset([1, "甲", None])
print(f.isdisjoint("XYZ"), f.isdisjoint("乙甲"), f.isdisjoint([True]))
saved = f.isdisjoint
print(saved.__self__ is f, saved.__name__, saved.__qualname__)
print(saved(f), saved(frozenset()), saved({None}), saved([1.0]))
unbound = frozenset.isdisjoint
print(unbound is frozenset.isdisjoint, unbound.__objclass__ is frozenset)
print(unbound(f, [0]), frozenset.isdisjoint(f, ["甲"]))
it = iter([0, 1, 2])
print(saved(it), next(it))
print(frozenset().isdisjoint([]), f.isdisjoint([1, []]))
for item in [f, frozenset()]:
    try:
        item.isdisjoint([[]])
    except TypeError as error:
        print(str(error))
try:
    unbound(set(), [])
except TypeError as error:
    print(str(error))
try:
    saved(other=[])
except TypeError as error:
    print(str(error))
try:
    f.isdisjoint()
except TypeError as error:
    print(str(error))
print(len(f), hasattr(f, "add"), hasattr(f, "update"), hasattr(f, "clear"))
