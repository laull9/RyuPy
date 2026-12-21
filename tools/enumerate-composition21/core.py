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
