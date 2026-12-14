from pause import Pause


class Base:
    def mark(self):
        return self.label


def done(current):
    try:
        current.send(None)
    except StopIteration as stop:
        print("done", stop.value)


escaped = []


def keep(c):
    return c


def reject(c):
    print("decorator", Mid is old)
    escaped.append(c)
    raise ValueError("failed")


def fail():
    print("body", Mid is old)
    raise ValueError("body")


@keep
class Mid:
    pass


old = Mid
try:
    @keep
    class Mid(Base):
        async def run(self):
            await Pause()
            return super().mark()
        field = fail()
except ValueError as e:
    print(str(e), Mid is old)
try:
    @reject
    class Mid(Base):
        async def run(self):
            await Pause()
            return super().mark(), __class__ is escaped[0]
except ValueError as e:
    print(str(e), Mid is old)
a = escaped[0]()
a.label = 37
c = a.run()
print(c.send(None))
done(c)
