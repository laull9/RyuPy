from types import MethodType
class Owner:
    def method(self,x=3):
        return self,x
a=Owner()
f=Owner.method
for receiver in (a,0,""):
    m=MethodType(f,receiver)
    print("constructor",type(m) is MethodType,m.__self__ is receiver,m.__func__ is f,m()[0] is receiver,m()[1])
try:
    g=f.__get__
except AttributeError:
    print("descriptor-unavailable")
else:
    print("descriptor-shape",type(g).__name__,g.__self__ is f,g.__name__)
    for receiver in (a,0,""):
        method=g(receiver)
        print("get-bind",type(method) is MethodType,method.__self__ is receiver,method.__func__ is f,method()[0] is receiver,method()[1])
    print("nonbinding",g(None,Owner) is f,g(a,7).__self__ is a)
    try:
        g(None)
    except TypeError as e:
        print("none",type(e).__name__,str(e))
f.__get__="shadow"
print("custom",f.__get__,a.method().__class__.__name__,a.method()[0] is a)
del f.__get__
try:
    print("unshadowed",f.__get__(a).__self__ is a)
except AttributeError:
    print("unshadowed-unavailable")
