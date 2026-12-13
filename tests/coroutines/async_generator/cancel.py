events = []


class Pause:
    def __await__(self):
        return (yield "pause")


async def controlled():
    try:
        await Pause()
        yield "unexpected"
    finally:
        events.append("clean")
        await Pause()
        events.append("done")


async def invalid():
    try:
        yield 7
    finally:
        yield 8


async def broken():
    try:
        yield 9
    finally:
        await Pause()
        raise LookupError("failed cleanup")


def drive(what, task):
    try:
        print(what, "wait", task.send(None))
    except StopIteration as stop:
        print(what, "done", stop.value)
    except StopAsyncIteration:
        print(what, "end")
    except GeneratorExit:
        print(what, "exit")
    except ValueError as caught:
        print(what, "cancel", caught is error)
    except LookupError as caught:
        print(what, "failure", str(caught))
    except RuntimeError as caught:
        print(what, "runtime", str(caught))


error = ValueError("cancel")
current = controlled()
op = current.__anext__()
drive("before", op)
print(current.ag_running, op.throw(error), events)
busy = current.__anext__()
drive("busy", busy)
print(current.ag_running)
drive("cancel", op)
print(current.ag_running, events)
drive("reused", busy)
drive("new", current.__anext__())
current = invalid()
drive("started", current.__anext__())
drive("bad-close", current.aclose())
print(current.ag_running)
drive("after", current.__anext__())
current = broken()
drive("started", current.__anext__())
op = current.aclose()
drive("cleanup", op)
drive("raising", op)
print(current.ag_running)
drive("closed", current.__anext__())
