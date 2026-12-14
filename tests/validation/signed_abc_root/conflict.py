from abc import ABCMeta
from collections.abc import Sized
from enum import EnumMeta
try:
    class Conflict(Sized,metaclass=EnumMeta):
        pass
except TypeError as e:
    print("metaclass conflict" in str(e))
