from pause import Pause


class Base:
    def mark(self):
        return self.label


def done(current):
    try:
        current.send(None)
    except StopIteration as stop:
        print("done", stop.value)


events = []


class Mid(Base):
    async def run(self):
        try:
            await Pause()
        finally:
            events.append(super().mark())


x = Mid()
x.label = 28
c = x.run()
print(c.send(None))
err = ValueError("cancel")
try:
    c.throw(err)
except ValueError as e:
    print(e is err)
c = x.run()
print(c.send(None))
c.close()
print(events)
