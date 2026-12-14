from collections.abc import Sized
class Pending(Sized):
    pass
class Filled(Pending):
    def __len__(self):
        return 10
print(type(Sized) is type, type(Pending) is type, type(Filled) is type)
print(type(Sized) is type(Pending), type(Sized) is type(Filled))
