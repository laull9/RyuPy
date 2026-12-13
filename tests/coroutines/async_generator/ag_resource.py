events = []


class Pause:
    def __await__(self):
        return (yield "checkpoint")


class Resource:
    async def __aenter__(self):
        events.append("begin")
        await Pause()
        events.append("open")
        return 17

    async def __aexit__(self, kind, error, trace):
        events.append(("exit", error is None, error is original, trace is None))
        await Pause()
        events.append("closed")


async def dependency():
    async with Resource() as session:
        yield session
        events.append("resumed")


async def consume():
    values = []
    async for value in dependency():
        values.append(value)
    else:
        events.append("done")
    return values


async def dead():
    if False:
        yield 1


def step(label, op):
    try:
        print(label, "wait", op.send(None))
    except StopIteration as stop:
        print(label, "ready", stop.value)
    except StopAsyncIteration:
        print(label, "end")
    except ValueError as caught:
        print(label, "error", caught is original)


original = ValueError("cancel")
consumer = consume()
step("normal", consumer)
step("normal", consumer)
step("normal", consumer)
print(events)
for mode in ["throw", "close"]:
    events.clear()
    current = dependency()
    op = current.__anext__()
    step(mode, op)
    step(mode, op)
    cleanup = current.athrow(original) if mode == "throw" else current.aclose()
    step(mode, cleanup)
    step(mode, cleanup)
    step(mode, current.__anext__())
    print(events)
step("unreachable", dead().__anext__())
