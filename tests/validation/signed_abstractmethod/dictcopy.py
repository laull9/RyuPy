from abc import abstractmethod
from collections.abc import Sized
def real(self): return 1
def fake(self): return 2
abstractmethod(real)
fake.__dict__=real.__dict__
class Pending(Sized):
    __len__=fake
print(Pending.__abstractmethods__ == frozenset(("__len__",)))
