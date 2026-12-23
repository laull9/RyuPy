def owner():
    def bootstrap(*args, _owner=None, **kwargs):
        return args
    def exact(user, path, count, *, mode, second, **extra):
        return target(user, path, count, mode=mode, second=second, **extra)
    return bootstrap,exact

def record(*args,**kwargs):
    return args,kwargs

target=record
wrapper, donor=owner()
wrapper.__defaults__=(3,)
wrapper.__kwdefaults__={"mode": 42, "second": None}
wrapper.__code__=donor.__code__
wrapper.__qualname__='relabelled'
for kw in ({},dict(mode=2),dict(second=None,mode=2),dict(mode=5,other=9,path=8)):
    try:
        wrapper(1,2,3,4,**kw)
    except TypeError as exc:
        print(str(exc))
wrapper.__defaults__=(1,2,3,4)
try:
    wrapper(1,2,3,4)
except TypeError as exc:
    print(str(exc))
print(wrapper())
wrapper.__kwdefaults__.clear()
try:
    wrapper()
except TypeError as exc:
    print(str(exc))
