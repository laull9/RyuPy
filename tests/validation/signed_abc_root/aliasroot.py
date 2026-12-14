import abc
from abc import ABCMeta as Kept
def fake(name,bases,ns):
    return 123
abc.ABCMeta=fake
class Base(metaclass=Kept):
    pass
print(type(Base) is Kept,Base.__abstractmethods__==frozenset(),abc.ABCMeta is fake)
