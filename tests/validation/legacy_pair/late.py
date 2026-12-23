from typing import Generic, TypeVar
T = TypeVar("T")
class Left:
    def read(self):
        return self.n

base = Left
a = Generic[T]
class Pair(Left, Generic[T]):
    def show(self):
        return self.read()

x = Pair()
x.n = 71
print(isinstance(x, Left), isinstance(x, Generic), x.show())
def second(self):
    return self.n + 4
Left.read = second
Left = object
print(Pair.__base__ is base, Pair.__orig_bases__[0] is base, Pair.__orig_bases__[1] is a)
print(Pair.__parameters__[0] is T, Pair.__mro__[1] is base, x.show())
