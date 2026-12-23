# 显式字节序是两版共同契约；每一行均来自真实入口调用。
def attempt(fn, *args, **kwargs):
    try:
        print("ok", fn(*args, **kwargs))
    except (ValueError, TypeError, OverflowError) as error:
        print(type(error).__name__, str(error))


f = int.from_bytes
print(f.__self__ is int, f.__name__, f.__qualname__, f.__module__)
print(f is int.from_bytes, f == int.from_bytes, (1).from_bytes.__self__ is int)
print(bool.from_bytes.__self__ is bool, True.from_bytes.__self__ is bool)
print(bool.from_bytes(b"\x80", "big", signed=True), False.from_bytes(b"", "big"))
print((0).from_bytes(b"\x02", "big"), int.from_bytes(byteorder="little", bytes=b"\x01\xff", signed=True))
for raw in (b"", b"\x00", b"\xff", b"\x80\x01", b"\x01\x80", b"\x80" * 8,
            b"\xff" * 9, b"\x80" * 33, b"\x80\x01\x00\x00" * 25):
    for order in ("little", "big"):
        for sign in (False, True):
            expected = int.from_bytes(raw, order, signed=sign)
            view = memoryview(b"\x11" + raw + b"\x22")[1:-1].cast("c")
            print(len(raw), order, sign, expected,
                  expected == f(bytearray(raw), order, signed=sign),
                  expected == f(view, order, signed=sign),
                  expected == f(list(raw), order, signed=sign),
                  expected == f(tuple(raw), order, signed=sign))
for data in ([1, True, 0, False], [1, 256], [-1], [1 << 150], [1.5], "x", 1, None):
    attempt(f, data, "big")
attempt(f, b"\xff", "biG")
attempt(f, b"x", None)
attempt(f, b"x", b"little")
attempt(f, b"\xff", "big", nope=1)
attempt(f, b"x", "big", bytes=b"x")
attempt(f, b"x", "big", byteorder="big")
attempt(f, b"x", "big", True, 1)
attempt(f)
released = memoryview(b"abc")
released.release()
attempt(f, released, "little")


class Other:
    @classmethod
    def from_bytes(cls, data, order):
        return ("ordinary", cls is Other, data, order)


print(Other.from_bytes(b"\x02", "big"))
