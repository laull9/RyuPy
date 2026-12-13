# 原生协程的词法类与当前首参；所有协程真实暂停并完成或关闭。
events = []


from pause import Pause


class Base:
    def mark(self):
        return self.label


class Child(Base):
    def sync(receiver):
        return super().mark()

    async def call(receiver, replacement):
        events.append(("before", super().mark(), __class__ is original))
        await Pause()
        events.append(("after", super().mark(), __class__ is original))
        receiver = replacement
        await Pause()
        return super().mark()

    async def deleted(receiver):
        del receiver
        await Pause()
        return super()

    async def attr_deleted(receiver):
        del receiver
        await Pause()
        return super().mark()

    async def cycle(receiver):
        try:
            await Pause()
        finally:
            events.append(("clean", super().mark()))

    async def reenter(receiver):
        await Pause()
        reenter()
        return super().mark()


def done(current):
    try:
        current.send(None)
    except StopIteration as stop:
        print("done", stop.value)


def reenter():
    try:
        running.send(None)
    except ValueError as error:
        print("reentry", str(error))


original = Child
a = Child()
a.label = "a"
b = Child()
b.label = "b"
print(a.sync())
left = a.call(b)
right = b.call(a)
print(left.send(None), right.send(None))
Child = Base
print(left.send(None), right.send(None))
done(right)
done(left)
print(events)
deleted = a.deleted()
print(deleted.send(None))
try:
    deleted.send(None)
except RuntimeError as error:
    print("del", str(error))
attr_deleted = a.attr_deleted()
print(attr_deleted.send(None))
try:
    attr_deleted.send(None)
except UnboundLocalError as error:
    print("attr-del", str(error))
cancelled = a.cycle()
print(cancelled.send(None))
cancel = ValueError("cancel")
try:
    cancelled.throw(cancel)
except ValueError as error:
    print("cancel", error is cancel)
closed = b.cycle()
print(closed.send(None))
closed.close()
running = a.reenter()
print(running.send(None))
done(running)
print(events)
