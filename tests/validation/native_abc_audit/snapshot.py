from collections.abc import Sized
class Pending(Sized):
    pass
def replaced(self):
    return 24
Pending.__len__ = replaced
class After(Pending):
    pass
print(Pending.__abstractmethods__ == frozenset(("__len__",)), After.__abstractmethods__ == frozenset())
try:
    Pending()
except TypeError:
    print("blocked")
print(len(After()))
