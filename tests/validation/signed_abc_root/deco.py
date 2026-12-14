from abc import ABCMeta, abstractmethod
class Root(metaclass=ABCMeta):
    __slots__=()
    async def __aenter__(self):
        return self
    async def __aexit__(self,exc_type,exc,tb):
        await self.finish()
    @abstractmethod
    async def finish(self):
        return 11
class Full(Root):
    async def finish(self):
        self.done=True
async def run(x):
    async with x as y:
        print(x is y)
    return x.done
try:run(Full()).send(None)
except StopIteration as e:print("finish",e.value)
