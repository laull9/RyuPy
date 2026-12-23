def make_pair():
    def bootstrap(*args, _owner=None, **kwargs):
        return args
    def reversed_args(a, b, *, mode, **rest):
        return destination(b, a, mode=mode, **rest)
    return bootstrap,reversed_args

destination = print
wrapped,bad = make_pair()
wrapped.__code__=bad.__code__
print("unreachable")
