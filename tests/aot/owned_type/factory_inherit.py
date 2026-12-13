"""A decorated product, single-inheritance propagation and a distinct caller."""
trace = []
before = []


class Instrument(type):
    def __call__(cls, x):
        trace.append(("alloc", cls.__name__, x))
        if x < 0:
            return None
        return type.__call__(cls, x)


def replace(original):
    before.append(original)
    trace.append("decorator")
    return Instrument(original.__name__, original.__bases__, original.__dict__.copy())


@replace
class Base:
    __slots__ = ()
    trace.append("once")

    def __init__(self, x):
        trace.append(("init", type(self).__name__, x))

    def __call__(self):
        return 9


class Leaf(Base):
    __slots__ = ()


assert type(before[0]) is type and type(Base) is Instrument and type(Leaf) is Instrument
assert Leaf.__base__ is Base and not issubclass(Leaf, before[0])
assert Leaf.__mro__ == (Leaf, Base, object)
assert isinstance(Base, Instrument) and isinstance(Leaf, Instrument)
assert not issubclass(Leaf, Instrument) and issubclass(Instrument, type)
x = Leaf(7)
assert x() == 9 and isinstance(x, Base) and not isinstance(x, Instrument)
assert Leaf(-2) is None and type(type.__call__(Leaf, -2)) is Leaf
assert trace == ["once", "decorator", ("alloc", "Leaf", 7), ("init", "Leaf", 7),
                 ("alloc", "Leaf", -2), ("init", "Leaf", -2)]
print(trace)
