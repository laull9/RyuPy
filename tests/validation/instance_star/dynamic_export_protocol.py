"""CPython 即时对照：普通模块星号导出的迟到错误、序列活读、绑定顺序；不作为 RyuPy 执行入口。"""
import sys
from types import ModuleType


def transfer(module, target):
    sys.modules[module.__name__] = module
    try:
        exec("from " + module.__name__ + " import *", target)
    except (TypeError, AttributeError, StopIteration) as error:
        print(type(error).__name__, str(error))
    print([(k, v) for k, v in target.items() if k != "__builtins__"])


a = ModuleType("implicit_keys")
a.first = 4
a.__dict__[23] = "bad"
a.last = 5
transfer(a, {"last": "old"})

b = ModuleType("explicit_names")
b.__all__ = ["first", 23, "last"]
b.first = 4
b.last = 5
transfer(b, {"last": "old"})

b._private = 8
b.last = 9
b.__all__ = ("_private", "absent", "last")
transfer(b, {"last": 0})
b.__all__ = ["last", "_private", "last"]
transfer(b, {"last": 0})

c = ModuleType("indexed_names")
target = {}
events = []


class Names:
    __iter__ = None

    def __getitem__(self, i):
        events.append(i)
        if i == 0:
            return "one"
        if i == 1:
            assert target["one"] == 1
            c.two = 77
            c.__all__ = ()
            return "two"
        raise IndexError("end")


c.one, c.two, c.__all__ = 1, 2, Names()
transfer(c, target)
print(events)


class Fails:
    def __getitem__(self, i):
        if i == 0:
            return "one"
        raise StopIteration("marker")


c.__all__ = Fails()
transfer(c, {})
