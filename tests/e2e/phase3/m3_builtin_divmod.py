# 独立的二元槽，不能拆作 a // b 和 a % b。
import builtins


saved = divmod
print(saved is builtins.divmod, saved(*[7, -3]))
for a in (7, -7, 0, True, -9223372036854775808, 10**56 + 1):
    for b in (3, -3, -1, True, 10**28):
        q, r = divmod(a, b)
        print(q, r, q * b + r == a)

for x in (-0.0, 0.0, 1.0, -1.0, 6.0, -6.0):
    for y in (0.1, -0.1, 3, -3, 3.0, -3.0):
        print(divmod(x, y))
print(divmod(2**70 + 200000, 3.0)[1])
print(divmod(1, float("-inf")), divmod(-1, float("inf")))
for args in ((), (1,), (1, 2, 3), (1, 0), (1.0, -0.0), ("a", 2), (10**400, 1.0)):
    try:
        print(saved(*args))
    except (ZeroDivisionError, TypeError, OverflowError) as error:
        print(str(error))
try:
    saved(2, b=3)
except TypeError as error:
    print(str(error))


class Left:
    def __divmod__(self, other):
        print("left")
        return NotImplemented

    def __rdivmod__(self, other):
        return "reflected"

    def __mod__(self, other):
        raise AssertionError("mod")

    def __floordiv__(self, other):
        raise AssertionError("floor")


class Child(Left):
    def __rdivmod__(self, other):
        return "child first"


class Inherited(Left):
    pass


class Decline(Left):
    def __rdivmod__(self, other):
        print("decline")
        return NotImplemented


class Forward:
    def __divmod__(self, other):
        return "custom"


def shadow(divmod):
    return divmod(1, 2)


def callback(x, y):
    return x + y


print(shadow(callback))
print(divmod(Forward(), 1), divmod(2, Left()))
print(divmod(Left(), Child()), divmod(Left(), Inherited()))
for value in (Left(), Decline()):
    try:
        print(divmod(Left(), value))
    except TypeError:
        print("unsupported")
