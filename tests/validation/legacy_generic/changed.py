from typing import Generic, TypeVar


T = TypeVar("T")


class Root(Generic[T]):
    def mark(self):
        return self.label


A = Root[T]
Root.__parameters__ = ()
try:
    print(Root[T] is A)
except NotImplementedError as e:
    print("held", str(e))
