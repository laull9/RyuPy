import inspect
from functools import partial


class Controller:
    async def call(self):
        return 1


def sync():
    return 2


def refused(name, value):
    try:
        inspect.iscoroutinefunction(value)
    except NotImplementedError:
        print("denied", name)
    else:
        raise AssertionError(name)


refused("partial-bound", partial(Controller().call))
refused("unknown", Controller())
sync._is_coroutine_marker = True
refused("mark", sync)


def plain():
    return 3


plain.__partialmethod__ = True
refused("partialmethod", plain)
try:
    sync.__code__ = None
except NotImplementedError:
    print("denied", "code")
else:
    raise AssertionError("code")
