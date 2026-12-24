import abc
from collections.abc import Iterable, Mapping
from contextlib import AbstractContextManager
saved=abc.ABCMeta
base=abc.ABC
print("meta class",isinstance(saved,type),issubclass(saved,saved),issubclass(type,saved),issubclass(object,saved))
print("root identity",type(Iterable) is saved,type(Mapping) is saved,type(AbstractContextManager) is saved,AbstractContextManager.__base__ is base)
class ABCMeta:
    pass
class Ordinary:
    pass
print("ordinary",type(ABCMeta) is type,isinstance(ABCMeta,saved),issubclass(ABCMeta,saved),isinstance(Ordinary(),saved))
abc.ABCMeta=ABCMeta
abc.ABC=Ordinary
print("rebind",abc.ABCMeta is ABCMeta,abc.ABC is Ordinary,type(Iterable) is saved,type(base) is saved,AbstractContextManager.__base__ is base)
