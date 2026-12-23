import sys
def read():
    return __package__
import observer
owner = sys.modules["__main__"]
print(read() is None, owner.__package__ is None, observer.initial, observer.owner is owner)
owner.__package__ = 41
print(read(), owner.__package__)
__package__ = "changed"
print(read(), observer.owner.__package__)
del __package__
print(hasattr(owner, "__package__"))
print("builtin fallback", read() == "")
owner.__package__ = None
print(read() is None)
import plain
from pkg import child
print(plain.__package__ == "", child.__package__ == "pkg")
