# 单独进程，仅记录 CPython 可观察的公开令牌、弱持有及私有清表的真实边界。
import _abc
import abc
import collections.abc as c
import gc
import sys
import weakref

if sys.version_info[:3] != (3, 12, 13) or sys.implementation.name != "cpython" or not sys.flags.isolated:
    raise RuntimeError("use CPython 3.12.13 -IBS")
def require(ok):
    if not ok:
        raise AssertionError()
root = c.Mapping
class Parent:
    pass
class Child(Parent):
    pass
class Leaf(Child):
    pass
start = abc.get_cache_token()
require(not issubclass(Leaf, root))
for cls in (Parent, Parent, Child, Leaf, root, c.MutableMapping, dict):
    require(root.register(cls) is cls and abc.get_cache_token() == start + 1)
for cycle in (object,c.Collection,c.Sized,c.Iterable,c.Container):
    try:
        root.register(cycle)
    except RuntimeError as exc:
        require(str(exc) == "Refusing to create an inheritance cycle")
    else:
        raise AssertionError()
require(abc.get_cache_token() == start + 1)
def transient():
    class Local:
        pass
    class Sub(Local):
        pass
    require(root.register(Local) is Local)
    require(isinstance(Sub(), root) and issubclass(Sub, root))
    return weakref.ref(Local), weakref.ref(Sub)
a, b = transient()
gc.collect()
require(a() is b() is None and abc.get_cache_token() == start + 2)
require(not hasattr(root, "unregister"))
require(isinstance(Parent(), root) and issubclass(Leaf, c.Collection))
require(any(r() is Parent for r in _abc._get_dump(root)[0]))
root._abc_registry_clear()
require(not issubclass(Parent, root) and issubclass(Leaf, root))
root._abc_caches_clear()
require(not issubclass(Leaf, root) and issubclass(Leaf, c.Collection))
c.Collection._abc_caches_clear()
require(not issubclass(Leaf, c.Collection) and abc.get_cache_token() == start + 2)
print("cp-only: token, no public unregister, weak GC, independent private caches")
