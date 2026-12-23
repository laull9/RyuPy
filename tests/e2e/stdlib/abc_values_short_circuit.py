# 独立视图场景：all 不得在首个非法元素后继续触发用户 __getitem__。
import collections.abc as abc

class Bundle:
    def __init__(self):
        self.data = {}
        self.reads = []

    def __len__(self):
        return len(self.data)

    def __iter__(self):
        return iter(self.data)

    def __getitem__(self, name):
        self.reads.append(name)
        return self.data[name]

    def values(self):
        return abc.ValuesView(self)

    def items(self):
        return abc.ItemsView(self)

    def keys(self):
        return abc.KeysView(self)

def valid(bundle):
    return (isinstance(bundle, Bundle)
            and all(isinstance(key, str) for key in bundle)
            and all(isinstance(value, Bundle) for value in bundle.values()))

group = Bundle()
values, keys, items = group.values(), group.keys(), group.items()
print(valid(group), len(values), group.reads)
left, right = Bundle(), Bundle()
group.data["a"] = left
group.data["b"] = right
print(valid(group), len(keys), len(items), group.reads)
print(list(keys), list(values) == [left, right], ("a", left) in items)
group.reads.clear()
group.data["a"] = 3
print(valid(group), group.reads)
print(3 in values, list(keys), ("a", left) in items)
del group.data["a"]
print(len(values), list(keys), valid(group))
