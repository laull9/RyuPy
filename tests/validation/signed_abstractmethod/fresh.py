from abc import abstractmethod
from collections.abc import Sized
def factory(n):
    def length(self):
        return n
    return length
a=factory(8)
b=factory(9)
abstractmethod(a)
class Before(Sized):
    __len__=a
class After(Sized):
    __len__=b
print(a is b, Before.__abstractmethods__==frozenset(("__len__",)), After.__abstractmethods__==frozenset(), len(After()))
