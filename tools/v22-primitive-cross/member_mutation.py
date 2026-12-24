from functools import update_wrapper
class Owner:
    def method(self, x=5):
        return x+1
    @classmethod
    def cm(cls):
        return cls
class Derived(Owner):
    pass
a=Derived()
fn=Owner.method
fn.__self__="fake"
fn.__dict__["__class__"]="mask"
m=a.method
c=Derived.cm
n=int("123456789123456789123456789")
d=int.real
saved=n.as_integer_ratio
print("before",m.__self__ is a,m.__func__ is fn,m.__class__ is type(m),c.__self__ is Derived,saved.__self__ is n,d.__get__(n,int) is n)
def mutate(label,call):
    try:
        call()
    except (AttributeError,TypeError) as e:
        print(label,type(e).__name__)
def nset(): n.real=2
def ndel(): del n.real
def ntype(): int.real=2
def ntypedel(): del int.real
def dset(): d.__set__(n,2)
def ddel(): d.__delete__(n)
def mset(): m.__self__=None
def mdel(): del m.__func__
def mclass(): m.__class__=type(m)
def mclassdel(): del m.__class__
def cdel(): del c.__self__
def fclass(): fn.__class__=type(fn)
def fclassdel(): del fn.__class__
for label,operation in (("nset",nset),("ndel",ndel),("ntype",ntype),("ntypedel",ntypedel),("dset",dset),("ddel",ddel),("mset",mset),("mdel",mdel),("mclass",mclass),("mclassdel",mclassdel),("cdel",cdel),("fclass",fclass),("fclassdel",fclassdel)):
    mutate(label,operation)
def wrapper(x=0): return m(x)
update_wrapper(wrapper,m,assigned=("__name__","__self__"),updated=())
print("after",m.__self__ is a,m.__func__ is fn,c.__self__ is Derived,c() is Derived,m(),fn.__self__,fn.__dict__["__class__"],saved()[0] is n,int.real is d,wrapper.__self__ is a,wrapper(8))
