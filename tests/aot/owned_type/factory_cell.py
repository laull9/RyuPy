class Meta(type):
    pass

class Root(metaclass=Meta):
    __slots__ = ()
    def token(self):
        return 71

class Base(Root):
    __slots__ = ()
    def owner(self):
        return __class__
    def lexical(self):
        return super(__class__, self).token()
    def named(self):
        return super(Base, self).token()

class Inherited(Base):
    __slots__ = ()

old = []
pending = []
events = []

def observe(fn):
    pending.append(fn)
    try:
        fn(None)
    except NameError:
        events.append("body empty")
        return
    raise AssertionError("filled before Finish")

def rebuild(cls):
    old.append(cls)
    escaped = cls.__dict__.copy()["owner"]
    assert pending[0] is escaped
    assert escaped(None) is cls
    events.append("decorator filled")
    return Meta(cls.__name__, cls.__bases__, cls.__dict__.copy())

@rebuild
class Product:
    __slots__ = ()
    def owner(self):
        return __class__
    def lexical(self):
        super(__class__, self)
        return 23
    def named(self):
        super(Product, self)
        return 29
    observe(owner)

class Leaf(Product):
    __slots__ = ()

copy = Meta(Base.__name__, Base.__bases__, Base.__dict__.copy())
assert events == ["body empty", "decorator filled"]
assert pending[0](None) is old[0] and pending[0] is Product.owner
other = Meta(Product.__name__, Product.__bases__, Product.__dict__.copy())
assert other is not Product and other.owner is pending[0] and other().owner() is old[0]
print(events)
a = Base()
b = Inherited()
c = copy()
print("inherited", a.owner() is Base, b.owner() is Base, b.lexical(), b.named())
print("rebuild", copy is not Base, copy.owner is Base.owner, c.owner() is Base, c.owner() is copy)
try:
    c.lexical()
except TypeError:
    print("copy lexical rejected")
try:
    c.named()
except TypeError:
    print("copy named rejected")
x = old[0]()
y = Product()
z = Leaf()
print("product", old[0] is not Product, x.owner() is old[0], y.owner() is old[0], z.owner() is old[0])
print("actual", x.lexical(), y.named(), z.named())
try:
    y.lexical()
except TypeError:
    print("product lexical rejected")
try:
    z.lexical()
except TypeError:
    print("leaf lexical rejected")
try:
    x.named()
except TypeError:
    print("old named rejected")
