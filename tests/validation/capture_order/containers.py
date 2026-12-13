# 容器子类实参遮蔽；精确内建 list 和 dict 的正常调用。
class L(list):
    def f(self, x):
        print("old")


class D(dict):
    def f(self, x):
        print("old")


def replacement(x):
    print("next")


def shadow(obj):
    print("arg")
    obj.f = replacement
    return 42


def arg():
    print("arg")
    return 42


for obj in (L(), D()):
    obj.f(shadow(obj))
    obj.f(43)
items = []
items.append(arg())
print(items[0])
d = {}
print(d.get(arg()) is None)
