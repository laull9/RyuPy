# 类型身份来自真实模块载体，不能由同名普通类、字典键或缓存别名伪造。
import sys
import types
import fixtures
import fixtures.module_root_child
import fixtures as again
from importlib.machinery import ModuleSpec
from importlib.util import module_from_spec

M = type(sys)

class module:
    pass

class ModuleType(module):
    pass

for fake in (module, ModuleType):
    obj = fake()
    print(type(obj) is M, isinstance(obj, M), isinstance(obj, (M,)), issubclass(fake, M))
print(isinstance(module(), (M, module)), issubclass(module, (M, module)))
for value in (sys, types, fixtures, fixtures.module_root_child):
    print(type(value) is M, value.__class__ is M, isinstance(value, M), issubclass(type(value), M))
print(again is fixtures, sys.modules["fixtures"] is again, again.module_root_child.tag)
print(sys.modules["fixtures.module_root_child"] is again.module_root_child)
print(issubclass(M, object), issubclass(M, module), isinstance(M, M))

m = module_from_spec(ModuleSpec("module_identity_fresh", None))
d = m.__dict__
d["__class__"] = module
print(m.__class__ is M, type(m) is M, d["__class__"] is module)
m.__class__ = M
print(m.__class__ is M, d["__class__"] is module)
for bad in (module, object, 2, None):
    try:
        m.__class__ = bad
    except TypeError:
        print("rejected", getattr(m, "__class__") is M, d["__class__"] is module)
try:
    del m.__class__
except TypeError:
    print("delete", m.__class__ is M, d["__class__"] is module)
print("module_identity_fresh" in sys.modules, m.__dict__ is d)
