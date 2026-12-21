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
