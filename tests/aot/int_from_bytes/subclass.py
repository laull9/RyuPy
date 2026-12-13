# 仅在既有被动整数派生布局开启的 CLI + Runtime 上运行。
class Tag(int):
    pass


class Override(int):
    def from_bytes(self, data, order):
        return self + 5


convert = Tag.from_bytes
a = convert(b"\xff", "big", signed=True)
b = a.from_bytes([0, Tag(5)], "little")
print(type(a) is Tag, type(b) is Tag, a, b, convert.__self__ is Tag, a.from_bytes.__self__ is Tag)
print(convert.__name__, convert.__qualname__, Override(7).from_bytes(b"\x01", "big"))
a.from_bytes = lambda x, y: "shadow"
print(a.from_bytes(b"x", "big"), type(convert(b"x", "big")) is Tag)
print(bool.from_bytes(b"\x01", "big") is True)
