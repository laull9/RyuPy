class M(type):
    pass

class Owner(metaclass=M):
    __slots__ = ()
    def owner(self):
        return __class__

class Child(Owner):
    __slots__ = ()

escaped = Owner.__dict__.copy()["owner"]
copy = M(Owner.__name__, Owner.__bases__, Owner.__dict__.copy())
print(escaped(None) is Owner, Child().owner() is Owner, copy().owner() is Owner, copy.owner is escaped)
