# 未依赖第三方库：反向 ABC 顺序必须改变比较语义，空槽子类继续继承父槽和方法。
from collections.abc import Mapping as Table, Set as Members


class Rows(Table, Members):
    __slots__ = ("data",)

    def __init__(self, data):
        self.data = data

    def __len__(self):
        return len(self.data)

    def __iter__(self):
        return iter(self.data)

    def __getitem__(self, key):
        return self.data[key]


class Keys(Members, Table):
    __slots__ = ("data",)

    def __init__(self, data):
        self.data = data

    def __len__(self):
        return len(self.data)

    def __iter__(self):
        return iter(self.data)

    def __getitem__(self, key):
        return self.data[key]


class Child(Keys):
    __slots__ = ()


class Leaf(Child):
    __slots__ = ()


a = {"a": 1}
b = {"a": 2}
print(Rows(a) == Rows(b), Leaf(a) == Leaf(b))
print(Leaf(a)["a"], len(Leaf(b)), list(Leaf(a)))
try:
    Leaf(a).bad = 1
except AttributeError:
    print("no dict")
