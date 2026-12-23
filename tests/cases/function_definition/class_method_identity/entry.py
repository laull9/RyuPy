class Owner:
    @classmethod
    def actual(cls, x=5):
        return cls,x
    @staticmethod
    def plain(x=4):
        return x+1
class Derived(Owner):
    pass
a=Derived()
cm=Derived.actual
bm=a.actual
sm=a.plain
f=cm.__func__
f.__self__="ordinary"
f.__dict__["__class__"]="mask"
print("class-receivers",cm.__self__ is Derived,bm.__self__ is Derived,Owner.actual.__self__ is Owner)
print("class-source",cm.__func__ is bm.__func__,cm.__func__ is Owner.actual.__func__,cm.__class__ is type(cm),f.__class__ is type(f),f.__self__,f.__dict__["__class__"])
print("calls",cm()[0] is Derived,bm()[1],sm(),sm is Owner.plain,sm.__class__ is type(sm))
for obj in (cm,f):
    for v in (type(obj),None):
        try:
            obj.__class__=v
        except TypeError as e:
            print(type(e).__name__,str(e))
    try:
        del obj.__class__
    except TypeError as e:
        print(type(e).__name__,str(e))
try:
    cm.__self__=Owner
except AttributeError as e:
    print("readonly-self",str(e))
try:
    del cm.__func__
except AttributeError as e:
    print("readonly-func",str(e))
print("unchanged",cm.__self__ is Derived,bm.__func__ is f,f.__dict__["__class__"])
