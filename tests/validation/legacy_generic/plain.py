from pause import Pause


class Root:
    def mark(self):
        return self.label

    async def read(self):
        await Pause()
        return self.mark()


class Mid(Root):
    def sync(self):
        return super().mark(), __class__ is Actual

    async def run(self, replacement):
        saved = super
        left = await super().read()
        self = replacement
        return left, await saved().read(), __class__ is Actual


Actual = Mid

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
