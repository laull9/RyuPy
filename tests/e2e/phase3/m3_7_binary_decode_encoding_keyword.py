# 精确 bytes 与 bytearray 的 encoding 关键字走既有位置解码器；不改变错误归属。
for raw in (b"A\xc3\xa9", bytearray(b"A\xc3\xa9")):
    print(raw.decode(encoding="utf-8"), raw.decode(**{"encoding": "utf-8"}))
    print(raw.decode("utf-8") == raw.decode(encoding="utf-8"))
    try:
        raw.decode(encoding="nonexistent-ryupy-codec")
    except LookupError:
        print("unknown encoding")
    else:
        raise AssertionError("unknown codec accepted")
    for options in ({"wrong": "utf-8"}, {"encoding": 7}):
        try:
            raw.decode(**options)
        except TypeError:
            print("bad argument")
        else:
            raise AssertionError("invalid option accepted")
    try:
        raw.decode("utf-8", encoding="latin-1")
    except TypeError:
        print("duplicate")
    else:
        raise AssertionError("duplicate accepted")

mutable = bytearray(b"A")
mutable.append(66)
print(mutable.decode(encoding="ascii"))
class Owner:
    def decode(self, *, encoding):
        return "own-" + encoding
print(Owner().decode(encoding="ascii"))
