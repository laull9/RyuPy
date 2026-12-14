from abc import ABCMeta, abstractmethod
class Resource(metaclass=ABCMeta):
    __slots__ = ()
    @abstractmethod
    async def finish(self):
        return 7
print('root',type(Resource) is ABCMeta,Resource.__base__ is object,
      Resource.__abstractmethods__ == frozenset(('finish',)), Resource.finish.__isabstractmethod__)
try:
    Resource()
except TypeError as err:
    print('abstract',str(err))
else:
    raise AssertionError
