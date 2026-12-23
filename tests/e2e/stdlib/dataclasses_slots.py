# 原始类先装饰，再按原基类创建独立的固定槽替代类。
import dataclasses as dc

class Point:
    x: int
    y: int = 3
    labels: list = dc.field(default_factory=list)
    count: int = dc.field(default=7, init=False)

Original = Point
New = dc.dataclass(slots=True)(Original)
p = New(1)
q = New(x=1)
print(New is Original, New.__bases__ == Original.__bases__, issubclass(New, Original))
print(type(p) is New, isinstance(p, New), isinstance(p, Original))
print(New.__slots__, hasattr(p, "__dict__"), hasattr(Original, "__slots__"))
print(dc.is_dataclass(Original), dc.is_dataclass(New), New.__init__ is Original.__init__)
print(New.__dataclass_fields__ is Original.__dataclass_fields__)
print(New.x.__objclass__ is New, New.y.__name__, Original.y)
print(p, p == q, p.labels is q.labels, p.x + p.y)
print(New.__match_args__)
for f in dc.fields(p):
    print(f.name, f.init, f.default is dc.MISSING, f.default_factory is dc.MISSING)
p.y = 9
del p.x
print(p.y, hasattr(p, "x"))
p.x = 4
print(p.x + p.y)
try:
    p.extra = 7
except AttributeError:
    print("no dynamic attributes")
try:
    New()
except TypeError:
    print("missing")
try:
    New(1, unknown=2)
except TypeError:
    print("unknown")

@dc.dataclass(slots=True)
class Empty:
    pass

print(Empty.__slots__, hasattr(Empty(), "__dict__"), Empty())

@dc.dataclass(slots=True, frozen=True)
class Token:
    tag: int = 13

t = Token()
print(t, hash(t) == hash((13,)), hasattr(t, "__dict__"))
try:
    t.tag = 4
except dc.FrozenInstanceError:
    print("frozen")
try:
    t.other = 4
except TypeError:
    print("frozen unknown")

@dc.dataclass(slots=True, kw_only=True, match_args=False, eq=False)
class Options:
    size: int = 9
    name: str

o = Options(name="alpha")
print(o, o == Options(name="alpha"), hasattr(Options, "__match_args__"))
print(dc.fields(Options)[0].kw_only)
try:
    Options(3, "name")
except TypeError:
    print("keyword only")

@dc.dataclass(init=False, eq=False, slots=True, kw_only=True, match_args=False)
class Base:
    pass

print(Base(), Base.__slots__, hasattr(Base(), "__dict__"), "__init__" in Base.__dict__)

@dc.dataclass(slots=True)
class Item:
    x: int

u = Item(12)
print(Item.__slots__, type(u) is Item, Item.x.__objclass__ is Item, hasattr(u, "__dict__"))
try:
    del t.tag
except dc.FrozenInstanceError:
    print("frozen delete")

# 同名写回不能让编译器继续读取原始类；原类仍可经别名访问。
class Raw:
    value: int = 11

old = Raw
Raw = dc.dataclass(slots=True)(Raw)
current = Raw()
previous = old()
print(Raw is old, type(current) is Raw, type(previous) is old)
print(isinstance(current, old), isinstance(previous, Raw), issubclass(Raw, old))
print(Raw.__slots__, hasattr(current, "__dict__"), current.value, old.value)
print(Raw.value.__objclass__ is Raw, Raw.value.__get__(current, Raw))
print(Raw.__init__ is old.__init__, dc.fields(old)[0] is dc.fields(Raw)[0])
print(Options.__hash__ is object.__hash__, o == o, o == Options(name="alpha"))
labels = {o: 4}
prior_hash = hash(o)
o.size = 18
print(prior_hash == hash(o), labels[o], Options(name="alpha") not in labels)
try:
    Raw.value.__get__(previous, old)
except TypeError:
    print("wrong owner")
