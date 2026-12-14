from collections.abc import Sized
def custom(self):
    return 9
custom.__isabstractmethod__ = True
class Pending(Sized):
    __len__ = custom
print(Pending.__abstractmethods__ == frozenset(("__len__",)))
