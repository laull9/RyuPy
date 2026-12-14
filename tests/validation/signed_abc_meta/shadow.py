import abc
from collections.abc import Sized
class Fake:
    __abstractmethods__ = frozenset(("pretend",))
class Full(Sized):
    def __len__(self):
        return 23
real = abc.ABCMeta
abc.ABCMeta = Fake
print(type(Fake) is type, type(Fake()) is Fake, isinstance(Fake, real))
print(type(Full) is real, type(Sized) is real, Full.__class__ is abc.ABCMeta)
print(isinstance(Full, real), isinstance(Fake, real), len(Full()))
abc.ABCMeta = real
print(type(Full) is abc.ABCMeta, type(Fake) is type)
