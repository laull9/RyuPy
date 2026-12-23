class Owner:
    def method(self):
        return self
a=Owner()
f=Owner.method
def other(x):
    return x
g=f.__get__
h=f.__get__
z=other.__get__
print("wrapper",g is not h,g==h,g!=z,hash(g)==hash(h),{g:3,h:4}[g])
print("metadata",g.__self__ is f,g.__name__,g.__qualname__,g.__objclass__ is type(f),g.__class__ is type(g))
for args in ((),(None,None),(1,2,3)):
    try:
        g(*args)
    except TypeError:
        print("arity",len(args))
try:
    g(instance=a)
except TypeError:
    print("keyword")
try:
    g.__self__=a
except AttributeError:
    print("readonly",g.__self__ is f)
def capture(value):
    def bind(receiver, x=0):
        return value,receiver,x
    return bind
first=capture(11)
second=capture(23)
saved=first.__get__
bound=saved(a)
first.__get__=None
l=bound(7)
r=second.__get__(a)(9)
print("closure",bound.__func__ is first,bound.__self__ is a,l[0],l[1] is a,l[2],r[0],r[1] is a,r[2])
print("saved",saved(a)(8)[0],first.__get__ is None,Owner.method is f)
del first.__get__
print("unshadowed",first.__get__(a)(10)[0],a.method() is a)
