from collections.abc import Sized
class Pending(Sized):
    pass
class Filled(Pending):
    def __len__(self):
        return 13
print(Sized.__len__.__isabstractmethod__)
print(Pending.__abstractmethods__ == frozenset(("__len__",)))
try:
    Pending()
except TypeError:
    print("blocked")
else:
    print("wrong")
print(Filled.__abstractmethods__ == frozenset(), len(Filled()))
