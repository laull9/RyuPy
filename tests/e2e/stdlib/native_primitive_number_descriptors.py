import builtins
n=int("123456789123456789123456789")
f=-1.25
def method_info(v, attr):
    try:
        d=getattr(type(v),attr)
        print("descriptor",type(d).__name__,d.__name__,d.__qualname__,d.__objclass__.__name__,d is getattr(type(v),attr))
        m=getattr(v,attr)
        print("bound",type(m).__name__,m.__name__,m.__qualname__,m.__self__ is v,m==getattr(v,attr))
        print("result",m(),d(v),d.__get__(v,type(v))())
        print("unbound",d.__get__(None,type(v)) is d)
    except AttributeError:
        print("missing",type(v).__name__,attr)
def data_info(v, attr):
    try:
        d=getattr(type(v),attr)
        print("data",type(d).__name__,d.__name__,d.__qualname__,d.__objclass__.__name__,d is getattr(type(v),attr))
        print("get",d.__get__(v,type(v)),d.__get__(None,type(v)) is d)
    except AttributeError:
        print("missing",type(v).__name__,attr)
method_info(n,"as_integer_ratio")
method_info(True,"as_integer_ratio")
method_info(f,"as_integer_ratio")
method_info(n,"conjugate")
method_info(True,"conjugate")
method_info(f,"conjugate")
data_info(n,"real")
data_info(True,"numerator")
data_info(f,"imag")
try:
    print("shared",bool.real is int.real,bool.conjugate is int.conjugate,bool.as_integer_ratio is int.as_integer_ratio)
    print("ratio identity", n.as_integer_ratio()[0] is n)
except AttributeError:
    print("missing shared")
