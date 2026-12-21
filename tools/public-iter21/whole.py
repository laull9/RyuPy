class Cursor:
    def __init__(self):
        self.calls = 0
        self.opens = 0
    def __iter__(self):
        self.opens += 1
        return self
    def __next__(self):
        self.calls += 1
        if self.calls == 1:
            raise StopIteration("first")
        if self.calls == 2:
            return 7
        raise StopIteration

c = Cursor()
i = iter(c)
print(i is c, c.opens)
try:
    next(i)
except StopIteration as e:
    print(repr(e.value))
print(next(i, "fallback"), c.calls)

d = Cursor()
j = iter(d)
print(next(j, "fallback"), next(j, "fallback"), d.calls)

class Provider:
    def __init__(self, cursor):
        self.cursor = cursor
        self.opens = 0
    def __iter__(self):
        self.opens += 1
        return self.cursor

c = Cursor()
p = Provider(c)
i = iter(p)
print(i is c, p.opens, i.opens, i.calls)
print(iter(i) is i, c.opens)
try:
    iter(Provider([1]))
except TypeError:
    print("invalid __iter__")
print(next(i, "stop"), next(i), next(i, "stop"), c.calls)
xs = iter([4, 5])
print(iter(xs) is xs, next(xs), next(xs), next(xs, "end"))
d = iter({"a": 1, "b": 2})
print(iter(d) is d, next(d), next(d), next(d, "end"))
def value():
    return 42
f = iter(value, 42)
print(iter(f) is f, next(f, "end"))
