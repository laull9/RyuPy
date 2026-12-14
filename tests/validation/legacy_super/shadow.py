from pause import Pause


class Base:
    def mark(self):
        return self.label


def done(current):
    try:
        current.send(None)
    except StopIteration as stop:
        print("done", stop.value)


class Other:
    def mark(self):
        return 33


class Mid(Base):
    async def run(receiver, super):
        saved = super
        await Pause()
        super = Other
        return super().mark(), saved().mark()


a = Mid()
a.label = 19
c = a.run(super)
print(c.send(None))
done(c)
