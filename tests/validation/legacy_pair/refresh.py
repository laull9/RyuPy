from abc import ABCMeta, abstractmethod
from typing import Generic, AnyStr
class Resource(metaclass=ABCMeta):
    @abstractmethod
    def finish(self): pass
class Pending(Resource,Generic[AnyStr]): pass
def finish(self): return 5
Resource.finish=finish
class Current(Resource,Generic[AnyStr]): pass
print('snapshot',Pending.__abstractmethods__==frozenset(('finish',)),
      Resource.__abstractmethods__==frozenset(('finish',)),Current.__abstractmethods__==frozenset(),Current().finish())
try: Pending()
except TypeError: print('still abstract')
else: raise AssertionError
class More(ABCMeta):
    pass
class Derived(metaclass=More):
    pass
class Joint(Resource,Derived,Generic[AnyStr]):
    pass
print('selection',type(Joint) is More,Joint.__mro__ == (Joint,Resource,Derived,Generic,object))
