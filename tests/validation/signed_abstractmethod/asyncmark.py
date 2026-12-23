from abc import abstractmethod
from collections.abc import Sized
class Pending(Sized):
    def __len__(self):
        return 4
    @abstractmethod
    async def finish(self):
        return 7
class Done(Pending):
    async def finish(self):
        return 8
print(Pending.finish.__isabstractmethod__,Pending.__abstractmethods__==frozenset(("finish",)))
try:Pending()
except TypeError:print("blocked")
a=Done()
try:Pending.finish(a).send(None)
except StopIteration as stop:print("base",stop.value)
try:a.finish().send(None)
except StopIteration as stop:print("own",stop.value)
