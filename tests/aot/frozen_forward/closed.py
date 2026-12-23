def make():
    env=[]
    def bootstrap(*args, _owner=None, **kwargs):
        return env
    def exact(a,b,*,mode,**extra):
        return target(a,b,mode=mode,**extra)
    return bootstrap,exact
target = print
f, donor = make()
f.__code__=donor.__code__
print("unreachable")
