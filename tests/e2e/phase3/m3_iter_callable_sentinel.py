# iter 可调用源：验证惰性、相等协议以及提前终止后的状态。
from collections.abc import Iterable, Iterator

class Reader:
    def __init__(self):
        self.calls = 0
    def __call__(self):
        self.calls += 1
        if self.calls == 3:
            return []
        return self.calls

source = Reader()
it = iter(source, [])
print("lazy", source.calls, iter(it) is it, type(it).__name__)
print("abc", isinstance(it, Iterator), issubclass(type(it), Iterable))
print("values", next(it), it.__next__(), next(it, "stop"), next(it, "stop"), source.calls)

class Plain:
    pass

try:
    iter(Plain(), None)
except TypeError as e:
    print("invalid", str(e))

def identity_check():
    nan = float("nan")
    def give():
        return nan
    cursor = iter(give, nan)
    print("identity", next(cursor, "stop"))
identity_check()

class Accept:
    def __bool__(self):
        print("truth")
        return True
class Left:
    def __eq__(self, other):
        print("left")
        return Accept()
class Right:
    def __eq__(self, other):
        print("wrong-right")
        return False
def value_right():
    return Right()
print("asymmetric", next(iter(value_right, Left()), "stop"))

class Child(Left):
    def __eq__(self, other):
        print("child")
        return True
def value_child():
    return Child()
print("subtype", next(iter(value_child, Left()), "stop"))

def seven():
    return 7

class EqualityStops:
    def __init__(self):
        self.tests = 0
    def __eq__(self, other):
        self.tests += 1
        if self.tests == 1:
            raise StopIteration("compare")
        return False

cursor = iter(seven, EqualityStops())
try:
    next(cursor)
except StopIteration as e:
    print("explicit", e.value)
print("retry", next(cursor))
cursor = iter(seven, EqualityStops())
print("default", next(cursor, "fallback"), next(cursor, "bad"))
cursor = iter(seven, EqualityStops())
try:
    cursor.__next__()
except StopIteration as e:
    print("direct", e.value)
print("direct-retry", cursor.__next__())

class CallableStops:
    def __init__(self):
        self.calls = 0
    def __call__(self):
        self.calls += 1
        raise StopIteration("callable")
source = CallableStops()
cursor = iter(source, None)
try:
    next(cursor)
except StopIteration as e:
    print("cleared", e.value is None)
print("latched", next(cursor, "stop"), next(cursor, "stop"), source.calls)

class Retry:
    def __init__(self):
        self.calls = 0
    def __call__(self):
        self.calls += 1
        if self.calls == 1:
            raise ValueError("source")
        return 5
source = Retry()
cursor = iter(source, None)
try:
    next(cursor)
except ValueError as e:
    print("source-error", str(e))
print("source-retry", next(cursor), source.calls)
print("one-arg", list(iter([1, 2])))
