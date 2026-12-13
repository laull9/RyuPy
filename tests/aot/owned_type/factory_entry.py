"""Cold factory compiler entry. No imports, generated source, or hand-made tokens."""
events = []
saved = []


class Memo(type):
    def __init__(cls, name, bases, namespace):
        saved.append((bases, namespace))
        cls.entries = {}
        events.append(("meta", name, len(bases), "__qualname__" in namespace))

    def __call__(cls, key):
        events.append(("call", key))
        if key not in cls.entries:
            cls.entries[key] = type.__call__(cls, key=key)
        return cls.entries[key]


class Token(metaclass=Memo):
    __slots__ = ()
    events.append(("body", "Token"))
    payload = []

    def __init__(self, key):
        events.append(("init", key))


assert saved[0][0] == () and Token.__bases__ == (object,)
assert saved[0][1]["__qualname__"] == "Token"
assert "__qualname__" not in Token.__dict__ and "__doc__" not in saved[0][1]
assert "__doc__" in Token.__dict__ and "entries" not in saved[0][1]
first = Token(41)
assert Token(41) is first and type.__call__(Token, 41) is not first
assert isinstance(Token, Memo) and not issubclass(Token, Memo)
assert type(Token) is Memo and type(Memo) is type
assert isinstance(first, Token) and not isinstance(first, Memo)
view = Token.__dict__
Token.temp = 7
copy = view.copy()
del Token.temp
assert "temp" not in view and copy["temp"] == 7
old = Token
namespace = old.__dict__.copy()
rebuilt = Memo("Replacement", old.__bases__, namespace)
assert rebuilt is not old and not issubclass(rebuilt, old)
assert rebuilt.payload is old.payload and rebuilt.__init__ is old.__init__
assert saved[1][0] is old.__bases__ and saved[1][1] is namespace
assert "__qualname__" not in namespace and rebuilt.__qualname__ == "Replacement"
assert rebuilt.entries is not old.entries and namespace["entries"] is old.entries
namespace["payload"] = 5
assert rebuilt.payload is old.payload
assert rebuilt(41) is not first
assert events == [
    ("body", "Token"), ("meta", "Token", 0, True),
    ("call", 41), ("init", 41), ("call", 41), ("init", 41),
    ("meta", "Replacement", 1, False), ("call", 41), ("init", 41),
]
print(events)
print(list(rebuilt.__dict__.copy()), len(old.entries), len(rebuilt.entries))
