from itertools import islice, cycle

class Cursor:
    def __init__(self, stopping):
        self.calls = 0
        self.stopping = stopping
    def __iter__(self):
        return self
    def __next__(self):
        self.calls += 1
        if self.calls == 1:
            if self.stopping:
                raise StopIteration("marker")
            raise ValueError("marker")
        return self.calls

def check(start, stopping):
    c = Cursor(stopping)
    s = islice(c, start, 4)
    try:
        next(s)
    except StopIteration as e:
        print("stop", repr(e.value))
    except ValueError as e:
        print("error", str(e))
    print(next(s, "END"), c.calls, next(c))

check(0, False)
check(1, False)
check(0, True)
check(1, True)
