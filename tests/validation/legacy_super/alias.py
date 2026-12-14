from pause import Pause


class Base:
    def mark(self):
        return self.label


def done(current):
    try:
        current.send(None)
    except StopIteration as stop:
        print("done", stop.value)


class Mid(Base):
    async def run(receiver, replacement):
        saved = super
        await Pause()
        receiver = replacement
        return saved().mark(), super().mark()

    async def deleted(receiver):
        saved = super
        del receiver
        await Pause()
        return saved()


a = Mid()
b = Mid()
a.label = 11
b.label = 22
c = a.run(b)
print(c.send(None))
done(c)
d = a.deleted()
print(d.send(None))
try:
    d.send(None)
except RuntimeError as error:
    print("deleted", str(error))
