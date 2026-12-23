from abc import ABCMeta
from collections.abc import Sized
from contextlib import AbstractContextManager
class Pending(Sized):
    pass
class Filled(Pending):
    def __len__(self):
        return 19
print(type(Sized) is ABCMeta, type(Pending) is ABCMeta, type(Filled) is ABCMeta)
print(Sized.__class__ is ABCMeta, Pending.__class__ is ABCMeta, Filled.__class__ is ABCMeta)
print(isinstance(Sized, ABCMeta), isinstance(Pending, ABCMeta), isinstance(Filled, ABCMeta))
print(isinstance(Filled(), ABCMeta), isinstance(Filled, type), len(Filled()))
print(AbstractContextManager.__class__ is ABCMeta, isinstance(AbstractContextManager, ABCMeta))
print(ABCMeta.__module__, ABCMeta.__qualname__, type(ABCMeta) is type, ABCMeta.__class__ is type)
print(ABCMeta.__base__ is type, ABCMeta.__bases__ == (type,), ABCMeta.__mro__ == (ABCMeta, type, object))
print(issubclass(ABCMeta, type), issubclass(ABCMeta, ABCMeta), isinstance(ABCMeta, type), isinstance(ABCMeta, ABCMeta))
