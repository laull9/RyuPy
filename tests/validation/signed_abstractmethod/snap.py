from abc import abstractmethod
from collections.abc import Sized
@abstractmethod
def flag(self):
    return 25
class Before(Sized):
    __len__=flag
flag.__isabstractmethod__=False
class After(Before):
    pass
print(Before.__abstractmethods__==frozenset(("__len__",)),After.__abstractmethods__==frozenset(),len(After()))
del flag.__isabstractmethod__
class Last(Before):
    pass
print(Last.__abstractmethods__==frozenset(),len(Last()))
