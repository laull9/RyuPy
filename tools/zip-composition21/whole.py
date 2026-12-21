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

def check(use_default):
    right = iter([10, 20])
    z = zip(iter(read, Sentinel()), right)
    if use_default:
        print(next(z, "default"))
    else:
        try:
            next(z)
        except StopIteration as exc:
            print(repr(exc.value))
    print(next(z, "stopped"), next(right, "right-empty"))

check(False)
check(True)
# Source-derived expected four lines:
# 'compare'
# (7, 10) 20
# default
# (7, 10) 20

class Cursor:
    def __init__(self):
        self.n = 0
    def __iter__(self):
        return self
    def __next__(self):
        self.n += 1
        if self.n == 1:
            raise StopIteration("custom")
        if self.n == 2:
            raise ValueError("retry")
        return self.n

z = zip(zip(Cursor(), [11, 12]), [21, 22])
for _ in range(3):
    try:
        print(next(z))
    except StopIteration as exc:
        print(exc.value)
    except ValueError as exc:
        print(str(exc))

left = iter([1, 2, 3])
z = zip(left, [])
print(next(z, "stop"), next(z, "stop"), next(left))
left = iter([1, 2, 3])
z = zip([], left)
print(next(z, "stop"), next(z, "stop"), next(left))
same = iter([1, 2, 3, 4])
print(list(zip(same, same)))
print(next(zip(), "empty"))

right = iter([10, 20])
z = zip(iter(read, Sentinel()), right)
for item in z:
    print("unexpected", item)
print(next(z, "stopped"), next(right, "right-empty"))

