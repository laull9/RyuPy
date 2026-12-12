# 普通直接子类沿用父数据类元数据和成员描述符，并重新获得真实实例字典。
import copy
import dataclasses as dc


@dc.dataclass(slots=True)
class Base:
    x: int
    y: int = 3


class Child(Base):
    k: int = 5


a = Child(4)
print(type(a) is Child, Child.__base__ is Base, isinstance(a, Base), a.x, a.y, a.k, repr(a))
print(dc.is_dataclass(Child), dc.is_dataclass(a), Child.__dataclass_fields__ is Base.__dataclass_fields__)
print([f.name for f in dc.fields(a)], "__slots__" in Child.__dict__, Child.__slots__)
print(a.__dict__, a == Child(4), a == Base(4))
a.x = 10
a.y = 9
a.z = "ok"
print(a.__dict__, a.x, a.y, a.z)
a.__dict__["x"] = 19
print(a.x, Base.x.__get__(a, Child), a.__dict__["x"])
del a.x
print(hasattr(a, "x"), a.__dict__["x"])
try:
    Child(1, k=2)
except TypeError:
    print("reject new argument")
try:
    hash(a)
except TypeError:
    print("unhashable")


@dc.dataclass(slots=True, frozen=True)
class Locked:
    n: int = 2


class Record(Locked):
    annotation: str


c = Record()
print(c, c.__dict__, isinstance(c, Locked), hash(c) == hash((2,)))
for key in ["n", "annotation"]:
    try:
        setattr(c, key, 42)
    except Exception as e:
        print(key, type(e).__name__, str(e))
    try:
        delattr(c, key)
    except Exception as e:
        print(key, type(e).__name__, str(e))
print(c.__dict__, c.n)


@dc.dataclass(slots=True, eq=False)
class Owner:
    x: int


member = Owner.x
Owner.__slots__ = ("bogus",)


class Leaf(Owner):
    pass


b = Leaf(8)
print(copy.copy(Leaf) is Leaf, copy.deepcopy(Owner) is Owner)
print(Leaf.__slots__, b.x, b.__dict__, Leaf.__hash__ is object.__hash__)
print(b == Leaf(8), b == b)
seen = {b: 1}
b.x = 10
print(seen[b], member.__get__(b, Leaf))
Owner.x = 99
print(b.x, member.__get__(b, Leaf))
b.x = 27
print(b.__dict__, b.x)
Owner.x = member
print(b.x, b.__dict__)
Leaf.x = 13
print(b.x)
del Leaf.x
print(b.x)
Leaf.__hash__ = lambda self: 31
print(hash(b))
del Leaf.__hash__
print(seen[b])
