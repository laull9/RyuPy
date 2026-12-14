from pause import Pause
from typing import Generic, TypeVar


T = TypeVar("T")


class Root(Generic[T]):
    def mark(self):
        return self.label


    async def read(self):
        await Pause()
        return self.mark()


events = []


def keep(cls):
    return cls


def reject(cls):
    print("decorator", Mid is old, cls.__orig_bases__[0] is A)
    events.append(cls)
    raise ValueError("reject")


@keep
class Mid:
    pass


old = Mid
A = Root[T]
try:
    @reject
    class Mid(Root[T]):
        def sync(self):
            return super().mark(), __class__ is Actual

        async def run(self, replacement):
            saved = super
            left = await super().read()
            self = replacement
            return left, await saved().read(), __class__ is Actual
except ValueError as e:
    print(str(e), Mid is old)
Actual = events[0]

a = Actual()
b = Actual()
a.label = 17
b.label = 43
c = a.run(b)
print(a.sync(), c.send(None))
Mid = Root
print(a.sync(), c.send(None))
try:
    c.send(None)
except StopIteration as stop:
    print("done", stop.value)
