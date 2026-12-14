from abc import abstractmethod
from collections.abc import Sized
@abstractmethod
def first(self): return 4
class Pending(Sized):
    __len__=first
first.__isabstractmethod__=1
class Next(Pending):
    pass
print(Next.__abstractmethods__==frozenset(("__len__",)))
