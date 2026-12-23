import inspect
import keeper
from functools import partial

keeper.fail = True
try:
    import subject
except ValueError as caught:
    assert caught is keeper.failure
import subject
assert len(keeper.handles) == 2
old, old_change, old_events = keeper.handles[0]
current, change, live = keeper.handles[1]
assert current is subject.start and old is not current
assert old.__globals__ is not current.__globals__ and current.__globals__ is subject.__dict__

events = []


def regular():
    events.append("called")


def generate():
    events.append("generator")
    yield 1


async def produce():
    events.append("async generator")
    yield 2


class Controller:
    def plain(self):
        events.append("plain")

    async def endpoint(self):
        events.append("method")


def check(label, obj, routine, coro, gen, agen):
    got = (inspect.isroutine(object=obj), inspect.iscoroutinefunction(obj=obj),
           inspect.isgeneratorfunction(obj), inspect.isasyncgenfunction(obj))
    print(label, got)
    assert got == (routine, coro, gen, agen)


check("regular", regular, True, False, False, False)
check("gen", generate, True, False, True, False)
check("agen", produce, True, False, False, True)
check("method", Controller.plain, True, False, False, False)
check("unbound", Controller.endpoint, True, True, False, False)
bound = Controller().endpoint
check("bound", bound, True, True, False, False)
check("old", old, True, True, False, False)
check("old.change", old_change, True, False, False, False)
check("current", current, True, True, False, False)
check("current.change", change, True, False, False, False)
held = partial(old, ["held"])
check("held", held, False, True, False, False)
check("partial gen", partial(generate), False, False, True, False)
check("partial agen", partial(produce), False, False, False, True)
regular.__wrapped__ = current
regular.__name__ = current.__name__
regular.__qualname__ = current.__qualname__
check("renamed", regular, True, False, False, False)
current.__defaults__ = (77,)
check("new defaults", current, True, True, False, False)
check("old held", held, False, True, False, False)
assert not old_events and not live and not events
print("events", old_events, live, events)
