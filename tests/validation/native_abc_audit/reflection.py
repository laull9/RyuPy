from collections.abc import Sized
class Pending(Sized):
    pass
class Filled(Pending):
    def __len__(self):
        return 7
print(type(Sized).__name__,type(Pending).__name__,type(Filled).__name__)
print(type(Sized) is type(Pending), type(Filled) is type)
