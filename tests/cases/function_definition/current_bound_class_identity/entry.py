from functools import update_wrapper
class Base:
    def method(self,x=3):
        "method doc"
        return x+1
class Child(Base):
    pass
a=Child()
b=Child()
f=Base.method
f.__self__="pretend"
f.__dict__["__class__"]="fake-class"
f.note={"key":7}
m=a.method
n=b.method
print("function-class",f.__class__ is type(f),f.__dict__["__class__"])
print("method",m.__func__ is f,m.__self__ is a,n.__self__ is b,m.__class__ is type(m))
print("identity",m.__dict__ is f.__dict__,vars(m) is vars(f),m.note is f.note)
print("metadata",m.__name__,m.__doc__,m(),m.__defaults__ is f.__defaults__)
try:
    m.note=8
except AttributeError:
    print("readonly",m.note is f.note)
def wrapper(x=0): return m(x)
update_wrapper(wrapper,m,assigned=("__name__","__self__"),updated=())
print("wrapped",wrapper.__wrapped__ is m,wrapper.__self__ is a,wrapper.__name__,wrapper(9))
print("underlying",f.__self__)
try:
    f.__class__=type(f)
except TypeError:
    print("class-set-rejected")
else:
    print("class-set-fake",type(f) is f.__dict__["__class__"])
try:
    del f.__class__
except TypeError:
    print("class-delete-rejected")
except NotImplementedError:
    print("class-delete-unavailable")
