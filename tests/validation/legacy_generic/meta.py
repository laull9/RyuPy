from typing import Generic, TypeVar


T = TypeVar("T")


class Root(Generic[T]):
    def mark(self):
        return self.label


from typing import get_origin, get_args


class Other(Generic[T]):
    pass


A = Root[T]
B = Root[int]
print(A is Root[T], A is not B, A is not Other[T], B is Root[int])
print(A.__origin__ is Root, A.__args__[0] is T, A.__parameters__[0] is T)
print(B.__parameters__ == (), get_origin(B) is Root, get_args(B)[0] is int)
print(A.__mro_entries__((A,))[0] is Root, A.__mro_entries__(())[0] is Root)


class Leaf(Root[T]):
    pass


class Bound(Root[int]):
    pass


class Held(A):
    pass


print(Leaf.__bases__[0] is Root, Leaf.__orig_bases__[0] is A, Leaf.__parameters__[0] is T)
print(Bound.__orig_bases__[0] is B, Bound.__parameters__ == (), Held.__orig_bases__[0] is A)
print(Leaf.__mro__[0] is Leaf, Leaf.__mro__[1] is Root, Leaf.__mro__[2] is Generic)
