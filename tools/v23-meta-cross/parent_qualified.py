import abc
from contextlib import AbstractContextManager
class Child(abc.ABC):
    def value(self):
        return 23
print("child",Child().value(),Child.__base__ is AbstractContextManager.__base__,type(Child) is abc.ABCMeta)
