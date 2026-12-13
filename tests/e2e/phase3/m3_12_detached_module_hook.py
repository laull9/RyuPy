# 独立构造模块：缺失时查找一次，调用者负责 AttributeError 回退，绝不隐式挂载。
import sys
from types import ModuleType

m = ModuleType("sys")
other = ModuleType("sys")
events = []
marker = []
missing = AttributeError("hook missing")
boom = ValueError("hook failure")


def target(x):
    events.append("target")
    return x


def lookup(key):
    events.append(key)
    if key == "first":
        return m.nested
    if key == "missing":
        raise missing
    if key == "bad":
        raise boom
    if key == "action":
        return target
    return marker


def change():
    events.append("change")
    m.__getattr__ = replacement
    return marker


def replacement(key):
    events.append("new:" + key)
    return None


m.__getattr__ = lookup
m.present = None
print(m.present is None, m.__getattr__ is lookup, m.__dict__["__getattr__"] is lookup)
print(m.__class__ is ModuleType, m.__init__.__self__ is m, sys.modules["sys"] is sys)
print(hasattr(other, "first"), events)
print(m.first is marker, m.first is marker, "first" in m.__dict__)
print(getattr(m, "missing", marker) is marker, hasattr(m, "missing"))
try:
    m.missing
except AttributeError as ex:
    print(ex is missing)
try:
    getattr(m, "bad", None)
except ValueError as ex:
    print(ex is boom)
print(m.action(change()) is marker, m.action is None)
m.__dict__["__getattr__"] = lookup
print(m.again is marker, events)
m.__getattr__ = None
try:
    m.again
except TypeError:
    print("not callable")
del m.__getattr__
print(hasattr(m, "again"))
