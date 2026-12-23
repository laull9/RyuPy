from typing import Generic, TypeVar
T = TypeVar("T")
class Direct:
    pass
class Pair(Direct, Generic[T]):
    pass
print(Pair.__base__ is Direct)
Generic.extra = 3
try:
    print(Pair.__mro__[2] is Generic)
except NotImplementedError as e:
    print("held", str(e))
del Generic.extra
print(Pair.__mro__[2] is Generic)
