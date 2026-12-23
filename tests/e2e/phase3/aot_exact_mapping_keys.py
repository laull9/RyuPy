# 容器键的精确原生分派：相同 UTF-16 不代表相同码点；异构元素仍保留真实协议。
scalar = "\U0001f600"
pair = "\ud83d\ude00"
keys = {scalar: 1, pair: 2, ("a", scalar): 3, ("a", pair): 4}
print(len(keys), keys[scalar], keys[pair], keys[("a", scalar)], keys[("a", pair)])
print(len({("a", pair), ("a", scalar)}))
first = ("scope", "title", "field")
keys = {first: 0}
other = ("scope", "tit" + "le", "field")
keys[other] = 7
print(first is next(iter(keys)), len(keys), keys[first])
print({(1, True): 5}[(1.0, 1)])


class Alias:
    def __hash__(self):
        print("hash")
        return hash("name")

    def __eq__(self, other):
        print("equal", other)
        return other == "name"


named = ("index", Alias())
lookup = {named: "ok"}
print(lookup[("index", "name")])
lookup[("index", "name")] = "replaced"
print(next(iter(lookup)) is named, lookup[("index", "name")])
try:
    lookup[("bad", [])] = 1
except TypeError:
    print("unhashable", len(lookup))
