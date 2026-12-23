from typing import Generic, TypeVar


T = TypeVar("T")


class Root(Generic[T]):
    def mark(self):
        return self.label


try:
    print(Root[T] is Root[T])
except NotImplementedError as e:
    print("held", str(e))
