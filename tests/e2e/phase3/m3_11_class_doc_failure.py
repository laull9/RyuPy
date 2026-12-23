# 被装饰后的对象才是写入目标。源读取失败不得写目标，目标失败不得发布类。
class Box:
    pass

stamp = []
a = Box()
a.__doc__ = stamp
b = Box()
b.__doc__ = "old"

class Copies:
    def first(self):
        """stale"""
    first = a
    other = b
    other.__doc__ = first.__doc__
    first = b

print(b.__doc__ is stamp, Copies.first is b, Copies.other is b)
b.__doc__ = "old"

class ReadError:
    @property
    def __doc__(self):
        print("read")
        raise ValueError("source")

candidate = "unchanged"
try:
    class candidate:
        source = ReadError()
        receiver = b
        receiver.__doc__ = source.__doc__
        print("unexpected")
except ValueError as exc:
    print(str(exc), b.__doc__, candidate)

class Read:
    @property
    def __doc__(self):
        print("read again")
        return "value"

other = "second"
try:
    class other:
        source = Read()
        receiver = 3
        receiver.__doc__ = source.__doc__
        print("unexpected")
except AttributeError:
    print("failed write", other)

class Reject:
    @property
    def __doc__(self):
        return "before"
    @__doc__.setter
    def __doc__(self, value):
        print("write", value)
        raise RuntimeError("setter")

previous = "retained"
try:
    class previous:
        left = Read()
        right = Reject()
        if True:
            right.__doc__ = left.__doc__
        print("not reached")
except RuntimeError as exc:
    print(str(exc), previous)
