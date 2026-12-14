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
    async def run(receiver):
        await Pause()
        return super().mark()

    def generate(receiver):
        yield "pause"
        yield super().mark()


a = Mid()
a.label = 19
print(list(a.generate()))
