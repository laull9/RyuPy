def make_pair():
    def bootstrap(*args, _owner=None, **kwargs):
        return args
    def projected(x, y, *, enabled, **rest):
        return destination(x, y, enabled=enabled, **rest)
    return bootstrap, projected

def reenter(x, y, *, enabled, **rest):
    global destination
    destination = second
    return ("reenter", proxy(x, y+1, enabled=enabled, **rest))

def second(x,y,*,enabled,**rest):
    return x,y,enabled,rest

destination = reenter
proxy, loaded = make_pair()
first=proxy.__code__
proxy.__defaults__=(5,)
kw=proxy.__kwdefaults__
kw["enabled"]=True
proxy.__code__=loaded.__code__
print(proxy(9, newer=1))
del kw["enabled"]
try:
    proxy(9)
except TypeError:
    print("missing")
proxy.__kwdefaults__={"enabled":False}
proxy.__defaults__=None
try:
    proxy(9)
except TypeError:
    print("missing-pos")
print(proxy(9,None))
proxy.__code__=first
try:
    proxy(3)
except TypeError:
    print("missing-old")
print(proxy(3,_owner=None))
