from collections import defaultdict as D, OrderedDict as O
calls = []
def make():
    calls.append(1)
    return 42

d = D(make, a=2)
print(type(d) is D, issubclass(D, dict), isinstance(d, dict), isinstance({}, D))
print(D.get is dict.get, D.get.__objclass__ is dict, D.copy is dict.copy, D.copy.__objclass__ is D)
print(D.get({"x": 17}, "x"), dict.get(d, "a"), D.get(d, "b"), "b" in d, len(calls))
saved, dup = d.get, d.copy
print(saved.__self__ is d, dup.__self__ is d, saved("b", 11), len(calls))
print(d["b"], saved("b"), dict.get(d, "b"), len(calls))
leaf = dup()
base = dict.copy(d)
print(type(base) is dict, type(leaf) is D, type(D.copy(d)) is D, leaf.default_factory is make)
d["a"] = 7
print(saved("a"), leaf.get("a"), base.get("a"), len(calls))
print(leaf["c"], "c" in d, "c" in base, len(calls))
o = O()
print(O.get is dict.get, O.copy.__objclass__ is O, type(dict.copy(o)) is dict, type(o.copy()) is O)
for bad in (lambda: D.copy({}), lambda: D.copy(o), lambda: D.copy(d, 1),
            lambda: dict.get(D, "b"), lambda: D.get("x", 1), lambda: saved("a", default=1),
            lambda: D.get(d), lambda: dup(other=1), lambda: D.copy()):
    try:
        bad()
    except TypeError:
        print("TypeError")
print(len(calls))
