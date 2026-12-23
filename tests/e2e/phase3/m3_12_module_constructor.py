# 真实模块构造、字典与类型身份；不能按 CLR 名字判断用户类。
import sys
import types
import typing as t
from types import ModuleType as M

class PyModule:
    pass

class PyType:
    pass

class Derived(PyModule):
    pass

print(isinstance(sys, PyModule), isinstance(M, PyType), isinstance(Derived(), PyModule))
print(isinstance(PyType(), PyType), issubclass(Derived, PyModule), issubclass(PyType, M))
print(type(sys) is M, callable(M), M.__module__, M.__name__, M.__base__ is object)
print(M.__mro__ == (M, object), M.__bases__ == (object,), M.__class__ is type)

name = "unregistered_module_612"
doc = []
m = M(doc=doc, name=name)
first = m.__dict__
print(m, list(first), m.__doc__ is doc)
print(type(m) is M, m.__class__ is M, isinstance(m, M), type(first) is dict)
print(M(name) is m, M(name).__dict__ is first, name in sys.modules)
print(hasattr(m, "__builtins__"), hasattr(m, "__file__"), hasattr(m, "__path__"))
print(first["__spec__"], first["__loader__"], first["__package__"])
first["answer"] = 12
m.other = 15
print(m.answer, first["other"])
del m.answer
print("answer" in first)
try:
    m.__dict__ = {}
except AttributeError as ex:
    print(str(ex))
try:
    del m.__dict__
except AttributeError as ex:
    print(str(ex))

for args, kw in [([], {}), ([None], {}), ([42], {}), (["x"], {"name": "y"}),
                 (["x", 1, 2], {}), ([2], {"bad": 1}), ([], {"doc": 1, "bad": 2, "other": 3})]:
    try:
        M(*args, **kw)
    except TypeError as ex:
        print(str(ex))

m.__package__ = "fresh"
m.__file__ = "data.py"
try:
    m.__init__(1)
except TypeError:
    print(m.__name__, m.__doc__ is doc, m.__package__)
print(M.__init__(m, "new"))
print(m, first is m.__dict__, m.other, m.__doc__, m.__package__, m.__spec__, m.__loader__)
m.__init__(name="a.b", doc=doc)
print(m.__name__, m.__doc__ is doc, m.__package__, "a.b" in sys.modules)

def detect(_main: t.Optional[M] = None):
    return _main

hint = detect.__annotations__["_main"]
print(hint, hint is t.Optional[types.ModuleType], t.get_args(hint)[0] is M, hash(hint) == hash(t.Optional[M]))
print(detect(m) is m)
types.ModuleType = PyModule
print(type(m) is M, isinstance(m, types.ModuleType), M is type(sys))
types.ModuleType = M
print(type(types.ModuleType(name)) is M)
