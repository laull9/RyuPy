from _resources import AsyncResource, Self
from abc import ABCMeta
import typing
import _resources as api
print(api.AsyncResource is AsyncResource,api.Self is Self)
print(type(AsyncResource) is ABCMeta,Self is typing.Self,
      AsyncResource.__abstractmethods__==frozenset(("aclose",)))
try:
    AsyncResource()
except TypeError:
    print("abstract")
class Pause:
    def __await__(self):
        yield "suspend"
        return 7
class Owned(AsyncResource):
    async def aclose(self):
        self.events.append("begin")
        self.events.append(await Pause())
        self.events.append("end")
async def run(obj, error):
    async with obj as entered:
        obj.events.append(entered is obj)
        if error is not None:
            raise error
    return 3
print(type(Owned) is ABCMeta, Owned.__abstractmethods__==frozenset(),
      Owned.__aenter__ is AsyncResource.__aenter__,Owned.__aexit__ is AsyncResource.__aexit__)
for error in (None,ValueError("body")):
    obj=Owned()
    obj.events=[]
    op=run(obj,error)
    print(op.send(None),obj.events)
    try:
        op.send(None)
    except StopIteration as done:
        print("result",done.value,obj.events)
    except ValueError as exc:
        print("raised",exc is error,obj.events)
