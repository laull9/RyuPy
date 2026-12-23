# 原地成功、回退、异常，以及复杂目标的单次求值。
class Change:
    def __imatmul__(self, other):
        print("in place")
        self.value = other
        return self

class Fallback:
    def __imatmul__(self, other):
        print("fallback")
        return NotImplemented

    def __matmul__(self, other):
        print("new")
        return other

class Reflect:
    def __rmatmul__(self, other):
        print("reflected")
        return self

def target():
    print("target")
    return items

def index():
    print("index")
    return 0

def rhs():
    print("rhs")
    return [9]

a = Change()
items = [a]
target()[index()] @= rhs()
print(a is items[0], a.value)
b = Fallback()
old = b
b @= a
print(b is a, b is old)
r = Reflect()
x = 5
x @= r
print(x is r)
bad = 1
try:
    bad @= 2
except TypeError as exc:
    print(str(exc), bad)

class Stop:
    def __imatmul__(self, other):
        print("stop")
        raise ValueError("no fallback")

unchanged = Stop()
alias = unchanged
try:
    unchanged @= r
except ValueError as exc:
    print(str(exc), alias is unchanged)
