# 公共入口：只使用原生 collections.abc 真实根，不导入私有 _abc。
import collections.abc as abc
from collections.abc import Mapping as Real
from contextlib import AbstractContextManager as Manager

class Record:
    pass
class Child(Record):
    pass
class Grandchild(Child):
    pass
class Decoy:
    pass

r = Grandchild()
print("before", isinstance(r, Real), issubclass(Record, Real), issubclass(Child, abc.Collection))
alias = Real.register
print("binding", alias.__self__ is Real, alias.__func__ is Real.register.__func__,
      "register" in Real.__dict__, hasattr(Real, "unregister"))
abc.Mapping = Decoy
print("rebind", hasattr(abc.Mapping, "register"), alias(Record) is Record,
      isinstance(r, Real), isinstance(r, abc.Mapping))
abc.Mapping = Real
print("direct", Real.register(subclass=Record) is Record, Real.register(Child) is Child)
print("existing", Real.register(Real) is Real, Real.register(abc.MutableMapping) is abc.MutableMapping,
      Real.register(dict) is dict)
print("nominal", Real in Grandchild.__mro__, hasattr(r, "keys"), hasattr(r, "register"))
for root in (Real, abc.Collection, abc.Sized, abc.Container, abc.Iterable, abc.MutableMapping, abc.Sequence):
    print(root.__name__, issubclass(Grandchild, root), isinstance(r, root))
for invalid in (object, abc.Collection, abc.Sized, abc.Iterable, abc.Container, None, 5, r):
    try:
        Real.register(invalid)
    except (RuntimeError, TypeError) as error:
        print(str(error))

# 命中负缓存后补上协议；只有真正新增注册才使其他 ABC 的负缓存过期。
class Worker:
    pass
class Fresh:
    pass
def method(self):
    return None
print("context-before", issubclass(Worker, Manager))
Worker.__enter__ = method
Worker.__exit__ = method
Real.register(Record)
print("context-duplicate", issubclass(Worker, Manager))
print("context-new", Real.register(Fresh) is Fresh, issubclass(Worker, Manager))
del Worker.__enter__
class Another:
    pass
Real.register(Another)
print("context-positive", issubclass(Worker, Manager))
