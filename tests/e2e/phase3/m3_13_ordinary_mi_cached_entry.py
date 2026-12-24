from functools import cached_property

class Root:
    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail
    @cached_property
    def value(self):
        self.calls += 1
        if self.fail:
            self.fail = False
            raise ValueError("retry")
        return [self.calls]

class Left(Root):
    def order(self):
        return "left"
class Right(Root):
    def order(self):
        return "right"
class Join(Left, Right):
    pass

a = Join()
b = Join(True)
first = a.value
print("identity", first is a.value, first, a.calls)
print("descriptor", Join.value is Root.value, Root.value.attrname)
a.value = 77
print("assigned", a.value, a.calls)
del a.value
print("recomputed", a.value, a.calls, first is a.value)
try:
    b.value
except ValueError as err:
    print("retry", str(err), b.calls)
print("separate", b.value, b.calls, b.value is a.value)

print("mro", a.order(), isinstance(a, Left), isinstance(a, Right))

mapping = a.__dict__
print("dict", mapping is a.__dict__, mapping["value"] is a.value, mapping["calls"])
mapping["value"] = 91
print("dict-write", a.value, a.calls)
