# 未再次装饰的直接子类继承初始化、类型身份与字段映射，不生成新字段。
from dataclasses import dataclass, fields, is_dataclass


@dataclass
class Entry:
    code: str
    count: int = 3


class Counted(Entry):
    unit: str = "packet"

    def describe(self):
        return self.code + ":" + self.unit


x = Counted("a")
y = Counted(count=8, code="b")
print(type(x) is Counted, Counted.__base__ is Entry, isinstance(y, Entry))
print(is_dataclass(x), is_dataclass(Counted), x.describe(), repr(x), repr(y))
print(Counted.__init__ is Entry.__init__, "__init__" in Counted.__dict__)
print(Counted.__dataclass_fields__ is Entry.__dataclass_fields__, "__dataclass_fields__" in Counted.__dict__)
print([f.name for f in fields(x)], fields(Entry)[0] is fields(Counted)[0])
print(x == Counted("a"), x == Entry("a"), x == y)
x.count = 6
x.extra = 9
print(x.count, x.extra, repr(x), Counted("a").count)
try:
    Counted("x", unit="B")
except TypeError:
    print("own annotation is not an argument")
try:
    hash(x)
except TypeError:
    print("unhashable")


class Different(Entry):
    def __init__(self, n):
        self.code = "derived"
        self.count = n * 2


print(repr(Different(4)), [f.name for f in fields(Different)], Different.__init__ is Entry.__init__)
old = Different.__init__


def wrong(self, n):
    return n


Different.__init__ = wrong
try:
    Different(2)
except TypeError:
    print("init must return None")
Different.__init__ = old
print(Different(5))

# 单模块独立形状只用一个列表工厂；直接子类不需要重新装饰。
from dataclasses import field


@dataclass
class Bucket:
    jobs: list = field(default_factory=list)


class Pending(Bucket):
    pass


b1 = Pending()
b2 = Pending()
b1.jobs.append("run")
print(b1, b2, b1.jobs is b2.jobs)
