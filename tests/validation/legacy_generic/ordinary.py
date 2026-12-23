from typing import Generic, TypeVar


T = TypeVar("T")


class Root(Generic[T]):
    def mark(self):
        return self.label


class Fake:
    pass


parent = Fake
events = []


def record():
    events.append("body")
    return 1


try:
    class Result(parent):
        tag = record()

        async def method(self):
            return __class__
except NotImplementedError as e:
    print("held", str(e))
print(events)
