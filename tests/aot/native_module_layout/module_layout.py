"""Direct native module subclass, private identifiers and a real lazy error object."""
import sys
import types

from lazy_imports import DelayedImportErrorModule as Delayed

events = []


class Local(types.ModuleType):
    def __init__(self, label, *args, **kwargs):
        events.append(("before", list(self.__dict__)))
        self.token = label
        super().__init__(*args, **kwargs)
        events.append(("after", list(self.__dict__)))

    def __getattr__(self, key):
        events.append(("miss", key))
        if key == "boom":
            raise LookupError("missing", key)
        return (self.token, key)

    def label(self, s):
        return self.token + s


class Second(types.ModuleType):
    pass


class module:
    pass


def hook(key):
    if key == "missing":
        raise AttributeError("delegate")
    return "inner-" + key


a = Local("A", "same", "doc")
b = Local("B", name="same", doc=None)
c = Second("same")
print("layout", type(a) is Local, a.__class__ is Local, Local.__base__ is types.ModuleType,
      Local.__bases__ == (types.ModuleType,), Local.__mro__ == (Local, types.ModuleType, object))
print("relations", isinstance(a, types.ModuleType), isinstance(a, Local), issubclass(Local, types.ModuleType),
      isinstance(a, Second), isinstance(c, Second), isinstance(module(), types.ModuleType),
      issubclass(module, types.ModuleType))
print("before", "same" in sys.modules, a.__name__, a.__doc__, a.__package__, a.__loader__, a.__spec__)
print(a.__dict__ is a.__dict__, a.__dict__ is not b.__dict__, a.label("!"), b.label("?"), a.x, b.x)
a.__dict__["extra"] = "changed"
print(a.extra, b.extra)
a.__getattr__ = hook
print(a.present, a.missing)
try:
    print(b.boom)
except LookupError as e:
    print(e.args)
print(events)
types.ModuleType.__init__(b, "other", "new")
print(b.__name__, b.__doc__, b.token, b.__dict__["__name__"], "same" in sys.modules)
sys.modules["localmodslot"] = a
print(sys.modules["localmodslot"] is a, sys.modules["localmodslot"].label("!"), "same" in sys.modules)
for i in range(50):
    scratch = Local("C", "same")
print(a.token, b.token, a.__dict__["token"], a.new_key, a.__spec__ is None)
try:
    object.__new__(Local)
except TypeError as e:
    print(type(e).__name__, e.args)


class __Owner:
    __count = 4

    @classmethod
    def next(cls):
        cls.__count += 1
        return cls.__count

    def __init__(self, __token):
        self.__token = __token

    def __hidden(self):
        return self.__token, self.__count

    def inspect(self):
        return self.__hidden()

    def make(self):
        def callback(*args, __wrapper=None, **kwargs):
            return __wrapper, args, kwargs, self.__token
        callback.__kwdefaults__["_Owner__wrapper"] = 3
        return callback

    def untouched(self, **kw):
        return kw


class Child(__Owner):
    __count = 100
    def __hidden(self):
        return "other", self.__count
    def own(self):
        return self.__hidden()


class ___:
    def set(self):
        self.__name = 3


a = __Owner(9)
b = Child(11)
print("scope", a.next(), b.next(), a.inspect(), b.inspect(), b.own())
print("dict", "__count" in __Owner.__dict__, __Owner._Owner__count, Child._Child__count)
print("binding", __Owner._Owner__hidden.__name__, Child._Child__hidden.__name__)
print("literal", hasattr(a, "__token"), getattr(a, "_Owner__token"), a.untouched(__keyword=7))
callback = b.make()
print("kw", callback(), callback(1, __wrapper=2), callback(3, _Owner__wrapper=7))
empty = ___()
empty.set()
print("bare", empty.__name)


# 未修改的真实类；显式给出缺失模块的源数据，不伪造完整 traceback 或 loader。
meta = {"spec": "absent", "filename": "owner.py", "lineno": 35, "function": "parse",
        "code_context": ["    import absent\n"]}
m = Delayed(meta, "DelayedImportErrorModule")
print(type(m) is Delayed, isinstance(m, types.ModuleType), m.__class__ is Delayed)
print(list(m.__dict__), m.__name__, m.__spec__, m.__loader__, "DelayedImportErrorModule" in sys.modules)
print(m.__dict__["_DelayedImportErrorModule__frame_data"] is meta)
print(hasattr(m, "__file__"))
for i in range(2):
    try:
        m.absent
    except ModuleNotFoundError as e:
        print(str(e))
    meta["lineno"] = 47
