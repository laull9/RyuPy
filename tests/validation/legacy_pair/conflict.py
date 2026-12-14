from typing import Generic, AnyStr
from abc import ABCMeta, abstractmethod
events=[]
class Resource(metaclass=ABCMeta):
    @abstractmethod
    def close(self):
        pass
class Meta(type): pass
class Root(metaclass=Meta): pass
class Alias:
    def __mro_entries__(self, bases):
        events.append(bases[1] is self)
        return (Root,)
Failed=Resource
try:
    class Failed(Resource, Alias(), Generic[AnyStr]):
        events.append('wrong')
except TypeError as e:
    print('meta',events,Failed is Resource,str(e))
else:
    raise AssertionError
class Middle(Resource): pass
try:
    class Failed(Resource, Middle, Generic[AnyStr]):
        events.append('body')
except TypeError as e:
    print('c3',events,Failed is Resource,str(e))
else:
    raise AssertionError
try:
    class Failed(Resource, Resource, Generic[AnyStr]):
        events.append('duplicate')
except TypeError as e:
    print('repeat',events,Failed is Resource,str(e))
else:
    raise AssertionError
