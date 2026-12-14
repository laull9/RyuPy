from abc import abstractmethod
from collections.abc import Sized
class Pending(Sized):
    def __len__(self):
        return 4
    @staticmethod
    @abstractmethod
    def extra(self):
        return 7
print(Pending.__abstractmethods__==frozenset(("extra",)))
