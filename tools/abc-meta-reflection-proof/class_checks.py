from abc import ABCMeta
from collections.abc import Iterable
class Ordinary:
    pass
print("checks",isinstance(Iterable,ABCMeta),issubclass(Iterable,ABCMeta),isinstance(Ordinary,ABCMeta),issubclass(Ordinary,ABCMeta),isinstance(Ordinary(),ABCMeta),isinstance(1,ABCMeta))
try:
    issubclass(1,ABCMeta)
except TypeError:
    print("invalid class")
print("short",isinstance(Iterable,(ABCMeta,1)))
try:
    isinstance(Ordinary,(ABCMeta,1))
except TypeError:
    print("invalid tail")
