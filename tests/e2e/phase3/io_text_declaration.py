# 真实原生根的单基类声明；只访问类对象，不分配没有认证的流实例。
import io
import sys

class Log(io.TextIOWrapper):
    label = "log"
    def __del__(self):
        self.detach()

class Audit(Log):
    label = "audit"

root = io.TextIOWrapper
print(Log.__base__ is root, Audit.__base__ is Log)
print(Audit.__mro__[2:] == root.__mro__, tuple(Audit.mro()) == Audit.__mro__)
print(Audit.__bases__ is Audit.__bases__, Audit.__mro__ is Audit.__mro__)
print(issubclass(Audit, io.TextIOBase), issubclass(Audit, io.IOBase))
print(isinstance(sys.stdout, Audit), isinstance(sys.stdout, root))
print(Log.__del__ is Audit.__del__, Audit.label)
del Audit.label
print(Audit.label)
for owner in (root, Audit):
    first = owner.mro
    second = owner.mro
    print(first is second, first == second, first.__self__ is owner,
          first.__name__, first.__qualname__, first.__class__ is type(first))
