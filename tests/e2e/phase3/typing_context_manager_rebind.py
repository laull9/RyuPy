import typing as t
import contextlib as c
from contextlib import AbstractContextManager as A
from typing import ContextManager as C

class Cold:
    __enter__ = A.__enter__
    __exit__ = A.__exit__

class Warm(Cold): pass
class Later(Cold): pass
class Nominal(A):
    def __exit__(self, *args): pass
class AbstractContextManager: pass

alias = C[int]
print("warm", issubclass(Warm, A), isinstance(Warm(), C))
c.AbstractContextManager = AbstractContextManager
try:
    print("origin", t.get_origin(C) is A, t.get_origin(C[str]) is A, C[int] is alias)
    print("rebound", issubclass(Cold, A), issubclass(Cold, C), isinstance(Cold(), C))
    print("warm", issubclass(Warm, C), isinstance(Warm(), A))
    print("nominal", issubclass(Nominal, C), isinstance(Nominal(), A))
finally:
    c.AbstractContextManager = A
print("restored", issubclass(Cold, A), issubclass(Cold, C), issubclass(Later, A))
