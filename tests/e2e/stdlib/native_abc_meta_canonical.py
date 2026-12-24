from abc import ABCMeta, ABC
from collections.abc import Iterable, Mapping, Sequence
from contextlib import AbstractContextManager
print("meta",ABCMeta.__name__,ABCMeta.__module__,type(ABCMeta) is type,ABCMeta.__base__ is type,ABCMeta.__bases__==(type,),ABCMeta.__mro__==(ABCMeta,type,object),issubclass(ABCMeta,type),isinstance(ABCMeta,ABCMeta))
print("roots",type(Iterable) is ABCMeta, isinstance(Mapping,ABCMeta),issubclass(Sequence,ABCMeta),type(AbstractContextManager) is ABCMeta)
print("abc",type(ABC) is ABCMeta, AbstractContextManager.__base__ is ABC)
