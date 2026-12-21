class Sentinel:
    def __init__(self):
        self.first = True
    def __eq__(self, other):
        if self.first:
            self.first = False
            raise StopIteration("compare")
        return False

def read():
    return 7

def check(use_default, nested):
    e = enumerate(iter(read, Sentinel()), 10)
    right = iter([20, 21])
    z = zip(e, right) if nested else e
    if use_default:
        print(next(z, "default"))
    else:
        try:
            next(z)
        except StopIteration as exc:
            print(repr(exc.value))
    if nested:
        print(next(z, "stopped"), next(right, "right-empty"))
    else:
        print(next(z, "stopped"))

check(False, False)
check(True, False)
check(False, True)
check(True, True)

def source():
    yield 7
    return "final"

e = enumerate(source(), 10)
print(next(e))
for attempt in range(2):
    try:
        next(e)
    except StopIteration as exc:
        print(repr(exc.value))

e = enumerate(iter(read, Sentinel()), 30)
for item in e:
    print("unexpected", item)
print(next(e, "stopped"))

e = enumerate([4, 8], -2)
first = next(e)
print(next(e), first, next(e, "end"))
for i, value in enumerate([3, 6], 60):
    print(i, value)
