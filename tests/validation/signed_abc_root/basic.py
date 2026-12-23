from abc import ABCMeta, abstractmethod
Alias=ABCMeta
class Root(metaclass=Alias):
    __slots__=()
    @abstractmethod
    def value(self):
        return 9
print(type(Root) is ABCMeta, Root.__class__ is ABCMeta, Root.__mro__==(Root,object),Root.__base__ is object)
print(Root.__abstractmethods__==frozenset(("value",)))
try:Root()
except TypeError: print("blocked")
class Full(Root):
    def value(self):
        return 27
print(type(Full) is ABCMeta, Full.__abstractmethods__==frozenset(),Full().value())
