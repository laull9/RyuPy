events = []


class Pause:
    def __await__(self):
        return (yield "pause")


async def current():
    try:
        await Pause()
        yield 1
    finally:
        events.append("clean")


source = current()
step = source.__anext__()
print(step.send(None))
step.close()
print(source.ag_running, events)
try:
    source.aclose().send(None)
except RuntimeError as busy:
    print("busy", str(busy))
except StopIteration:
    print("closed")
