import abc
from abc import abstractmethod
from collections.abc import Sized
def f(self): return 3
saved = abstractmethod
print(abstractmethod(funcobj=f) is f, saved(f) is f, f.__isabstractmethod__)
class Pending(Sized):
    __len__=f
class Ready(Pending):
    def __len__(self):
        return 17
print(Pending.__len__ is f,Pending.__abstractmethods__ == frozenset(("__len__",)))
print(Ready.__abstractmethods__ == frozenset(), len(Ready()))
try:Pending()
except TypeError:print("blocked")
def no_marker(x):
    return x
abc.abstractmethod=no_marker
class Other(Sized):
    @abc.abstractmethod
    def __len__(self):
        return 21
print(Other.__abstractmethods__==frozenset(),len(Other()))
abc.abstractmethod=saved
