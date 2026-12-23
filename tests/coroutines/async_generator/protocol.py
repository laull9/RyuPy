# 仅用原生协议，禁止 asyncio 循环替代。
events = []


class Pause:
    def __await__(self):
        return (yield 'pause')


async def source():
    events.append('start')
    try:
        reply = yield 11
        events.append(('reply', reply))
        value = await Pause()
        events.append(('await', value))
        yield None
    except ValueError as exc:
        events.append(('caught', exc is error))
        yield 33
    finally:
        events.append('clean-in')
        await Pause()
        events.append('clean-out')


async def leak(kind):
    if kind:
        raise StopIteration(17)
    raise StopAsyncIteration(18)
    yield 1


def drive(label, op, value=None):
    try:
        print(label, 'suspend', op.send(value))
    except StopIteration as exc:
        print(label, 'ready', exc.value)
    except StopAsyncIteration:
        print(label, 'end')
    except Exception as exc:
        print(label, 'error', str(exc))


error = ValueError('injected')
a = source()
print(a.__aiter__() is a, events)
op = a.__anext__()
print(op.__await__() is op, events)
drive('first', op)
drive('reuse', op)
next_op = a.asend(22)
drive('send', next_op)
drive('busy', a.__anext__())
drive('busy-close', a.aclose())
drive('resume', next_op, 9)
drain = a.__anext__()
drive('cleanup', drain)
drive('end', drain)
drive('closed', a.__anext__())
drive('closed-throw', a.athrow(error))
drive('closed-close', a.aclose())
print(events)
b = source()
drive('wrong', b.asend(7))
drive('begin', b.__anext__())
drive('throw', b.athrow(error))
close = b.aclose()
drive('close-enter', close)
drive('close-exit', close)
drive('close-reuse', close)
drive('closed2', b.__anext__())
print(events)
cold = source()
drive('cold-close', cold.aclose())
drive('cold-after', cold.__anext__())
print(events)
for kind in (True, False):
    drive('leak', leak(kind).__anext__())
