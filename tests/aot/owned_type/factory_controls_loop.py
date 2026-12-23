"""Counterexamples: declared bases are not layout bases, original namespace is not the class dict."""
got = []
side = []


class Watch(type):
    def __init__(cls, name, bases, ns):
        got.append((bases, ns, cls.__bases__, cls.__qualname__))


class Nullary(metaclass=Watch):
    __slots__ = ()
    side.append("body")


class Explicit(object, metaclass=Watch):
    __slots__ = ()


assert got[0][0] == () and got[0][2] == (object,)
assert got[0][0] is not Nullary.__bases__
assert got[1][0] is Explicit.__bases__ and got[1][0] == (object,)
assert "__qualname__" not in Nullary.__dict__
empty = Nullary.__dict__.copy()
keys = list(empty)
from_empty = Watch("Fresh", (), empty)
assert got[2][0] == () and got[2][2] == (object,)
assert got[2][1] is empty and got[2][3] == "Fresh"
assert "__qualname__" not in empty and list(empty) == keys
assert "__qualname__" not in from_empty.__dict__
with_name = empty.copy()
with_name["__qualname__"] = "Outer.Only"
fresh = Watch("Copied", Explicit.__bases__, with_name)
assert got[3][1] is with_name and got[3][3] == "Outer.Only"
assert fresh.__qualname__ == "Outer.Only" and "__qualname__" not in fresh.__dict__
with_name["__qualname__"] = "Changed"
assert fresh.__qualname__ == "Outer.Only" and Explicit.__qualname__ == "Explicit"
bad = empty.copy()
bad["__qualname__"] = 1
try:
    Watch("Never", (), bad)
except TypeError:
    assert bad["__qualname__"] == 1
else:
    raise AssertionError("non-string __qualname__ accepted")
assert len(got) == 4 and side == ["body"]
rows = []
for a, b, c, d in got:
    rows.append((len(a), len(c), d, "__qualname__" in b))
print(rows, side)
