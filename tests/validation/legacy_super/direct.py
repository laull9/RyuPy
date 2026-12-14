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
    def mark(self):
        return "mid"

    async def run(receiver, replacement):
        print("before", super().mark(), __class__ is Mid)
        await Pause()
        receiver = replacement
        await Pause()
        return super().mark()


class Leaf(Mid):
    pass


a = Leaf()
b = Mid()
a.label = 11
b.label = 22
left = a.run(b)
right = b.run(a)
print(left.send(None), right.send(None))
print(left.send(None), right.send(None))
done(right)
done(left)
