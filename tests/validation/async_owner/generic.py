from pause import Pause

events = []

class Base:
    async def read(self):
        events.append(("enter", self.value))
        try:
            await Pause()
            return self.value
        finally:
            events.append(("exit", self.value))

class Owner(Base):
    async def read(self, other):
        await Pause()
        receiver = super
        self = other
        events.append(("owner", __class__ is original))
        return await receiver().read()

class Leaf(Owner):
    pass

original = Owner
first = Leaf()
first.value = 7
second = Leaf()
second.value = 19
co = first.read(second)
print(co.send(None))
Owner = Base
print(co.send(None))
try:
    co.send(None)
except StopIteration as done:
    print(done.value)
cancel = ValueError("cancel")
co = second.read(first)
print(co.send(None), co.send(None))
try:
    co.throw(cancel)
except ValueError as error:
    print(error is cancel)
print(events)
