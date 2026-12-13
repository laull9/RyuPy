# 两种类体、普通方法及用户散列返回值必须保有独立的类型、载荷和求值顺序。
class Ticket(int):
    def decode(self, key):
        return self ^ key

class Meter(int):
    def __reduce__(self, kind=type(None), values=()):
        return kind, values

class Room:
    def __hash__(self):
        return code

code = Ticket(2**61 + 3)
raw = int(code)
other = Meter(code)
print(Ticket is not Meter, type(code) is Ticket, code.__class__ is Ticket)
print(Ticket.__mro__ is Ticket.__mro__, Ticket.__bases__ is Ticket.__bases__)
print(issubclass(Ticket, int), issubclass(Meter, Ticket), isinstance(code, Meter))
print(type(code + 1) is int, code.decode(11), Ticket.decode(code, 11))
print(other < code, code > 4, code == other, code == raw, code != 0, int(+other))
print(type(raw) is int, other is not code, hash(code), hash(Room()), Room().__hash__() is code)
print(int.__new__(Ticket, code) is not code, int.__index__(code), int.__int__(code))
print(Meter('100', Ticket(3)), bool(Meter(0)), -Ticket(7), abs(int(other)))
seen = {code: 11}
seen[raw] = 14
print(len(seen), next(iter(seen)) is code, seen[other])
kind, args = other.__reduce__()
print(kind is type(None), args is other.__reduce__()[1], other.__reduce__(int, (8,))[1])

# 字段字典可替换。显式属性可遮蔽方法，却不改变数值槽或反射运算所见对象。
old = code.__dict__
old["tag"] = "old"
print(code.tag, code.__dict__ is old)
current = {"tag": "new", "__hash__": "not a slot"}
code.__dict__ = current
code.type_hint = "user"
print(old["tag"], code.tag, current["type_hint"], code.__hash__, hash(code))
del code.tag
print("tag" not in current, code.__dict__ is current)


class Reader:
    def __radd__(self, item):
        return item is code


print(code + Reader(), hash(code) == hash(raw))
