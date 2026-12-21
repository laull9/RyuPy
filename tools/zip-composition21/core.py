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
