def external(c, token):
    return c.__name__, token

class Implicit:
    def __init_subclass__(cls, token):
        return cls.__name__, token

class Alias:
    __init_subclass__ = external

class Explicit:
    @staticmethod
    def __init_subclass__(token):
        return "explicit", token

class NotFunction:
    __init_subclass__ = 7

for cls in [Implicit, Alias, Explicit]:
    value = cls.__init_subclass__
    kind = type(value).__name__
    print(kind, value("ok") if kind == "method" or cls is Explicit else "unbound")
print(NotFunction.__init_subclass__)

Implicit.__init_subclass__ = external
print(type(Implicit.__init_subclass__).__name__, Implicit.__init_subclass__(Alias, "late"))
