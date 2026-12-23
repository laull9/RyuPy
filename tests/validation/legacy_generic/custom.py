from typing import Generic, TypeVar


T = TypeVar("T")


class Root(Generic[T]):
    def mark(self):
        return self.label


A = Root[T]
events = []


def hook(cls, key):
    events.append("hook")
    return Root


Root.__class_getitem__ = classmethod(hook)
try:
    print(Root[T] is Root)
except NotImplementedError as e:
    print("held", str(e))
print(events)
