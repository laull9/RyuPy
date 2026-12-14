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
    async def run(receiver):
        saved = super
        await Pause()
        return super().mark(), saved().mark()


a = Mid()
a.label = 19
c = a.run()
print(c.send(None))
super = Other
done(c)
