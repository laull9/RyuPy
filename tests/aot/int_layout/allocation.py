# 构造调用负责分派，显式根分配不递归；同时保护非本类返回值和异常清理。
events = []


class Sample(int):
    def __new__(cls, raw, negative=False):
        events.append(raw)
        if negative:
            raw = -raw
        return int.__new__(cls, raw + 2)


class Select(int):
    def __new__(cls, obj):
        return obj


class Checked(int):
    def __new__(cls, value):
        if value < 0:
            raise ValueError("negative")
        return int.__new__(cls, value)


a = Sample(7, negative=True)
print(type(a) is Sample, isinstance(a, int), a + 8, hash(a), events)
b = int.__new__(Sample, 7)
print(type(b) is Sample, b + 8, events)
print(a.__new__ is Sample.__new__, a.__new__(Sample, 5), events)
a.__new__ = "field"
print(a.__new__, Sample(9), events)
print(Select(b) is b, Select(None) is None, type(Select(4)) is int)
print(Sample.from_bytes(b"\x02", "big"), events)
try:
    Checked(-1)
except ValueError as err:
    print(str(err))
print(type(Checked(8)) is Checked)
