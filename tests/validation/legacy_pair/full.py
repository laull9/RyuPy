from abc import ABCMeta, abstractmethod
from typing import Generic, AnyStr
class Resource(metaclass=ABCMeta):
    __slots__ = ()
    @abstractmethod
    async def finish(self):
        return 7
    async def __aenter__(self):
        return self
    async def __aexit__(self, exc_type, exc, tb):
        await self.finish()
class Pending(Resource, Generic[AnyStr]):
    pass
print('pending',type(Pending) is ABCMeta, Pending.__abstractmethods__ == Resource.__abstractmethods__)
try:
    Pending()
except TypeError:
    print('pending blocked')
else:
    raise AssertionError
a=Generic[AnyStr]
class Stream(Resource, Generic[AnyStr]):
    def __init__(self, n):
        self.n=n
    async def finish(self):
        await Pause()
        self.n+=1
print('stream',type(Stream) is ABCMeta, Stream.__base__ is Resource, Stream.__bases__ == (Resource,Generic),
      Stream.__mro__ == (Stream,Resource,Generic,object),Stream.__orig_bases__[0] is Resource,
      Stream.__orig_bases__[1] is a, Stream.__parameters__[0] is AnyStr,
      Stream.__abstractmethods__ == frozenset(),AnyStr.__constraints__ == (bytes,str))
b=Stream[AnyStr]
class Layer(Stream[AnyStr]):
    def __init__(self,n):
        super().__init__(n)
        self.owner = __class__
    async def finish(self):
        parent=super
        await parent().finish()
        self.same = self.owner is __class__
class Child(Layer):
    pass
print('layer',type(Layer) is ABCMeta, Layer.__base__ is Stream, Layer.__bases__ == (Stream,),
      Layer.__orig_bases__[0] is b, Layer.__parameters__[0] is AnyStr,
      Layer.__mro__ == (Layer,Stream,Resource,Generic,object), Layer.__abstractmethods__ == frozenset())
class Pause:
    def __await__(self):
        yield 101
async def run(x):
    async with x as y:
        print('enter',x is y,x.n)
    return x.n,x.owner is saved,x.same
saved=Layer
x=Child(4)
c=run(x)
print('pause',c.send(None),x.n)
Layer=Resource
Stream=object
try:
    c.send(None)
except StopIteration as e:
    print('exit',e.value)
else:
    raise AssertionError
