from collections.abc import Sized, Container
class Both(Sized, Container):
    pass
class Partial(Both):
    def __len__(self):
        return 2
class Done(Partial):
    def __contains__(self, item):
        return item == 1
print(Both.__mro__ == (Both, Sized, Container, object))
print(Both.__abstractmethods__ == frozenset(("__len__", "__contains__")))
print(Partial.__abstractmethods__ == frozenset(("__contains__",)))
try:
    Partial()
except TypeError:
    print("blocked")
x = Done()
print(Done.__abstractmethods__ == frozenset(), len(x), 1 in x, 0 in x)
