import donor
def make():
    def bootstrap(*args, _owner=None, **kwargs):
        return args
    return bootstrap
f=make()
try:
    f.__code__=donor.give().__code__
    print("unreachable")
except NotImplementedError as exc:
    print(str(exc), f("kept"))
