from abc import ABCMeta as Meta, ABC
from contextlib import AbstractContextManager
from collections.abc import Iterable, Sequence
from io import BytesIO
class Local:
    def work(self):return 17
class Managed(AbstractContextManager):
    def __exit__(self,kind,value,tb):return False
x=Managed()
local=Local()
m=local.work
f=Local.work
f.__self__="user"
f.__dict__["__class__"]="mask"
n=-1.25
ratio=n.as_integer_ratio
b=BytesIO(b'z')
close=b.close
print("meta",type(Managed) is Meta,type(Iterable) is Meta,type(Sequence) is Meta,AbstractContextManager.__base__ is ABC,type(ABC) is Meta,x.__enter__() is x,x.__exit__(None,None,None))
print("saved",m.__self__ is local,m.__func__ is f,m.__class__ is type(m),ratio.__self__ is n,close.__self__ is b,type(close) is type(ratio),ratio(),m())
def check(label,fn):
    try:fn()
    except (AttributeError,TypeError) as e:print(label,type(e).__name__)
def set_num():n.real=3
def del_num():del n.real
def set_method():m.__self__=None
def del_method():del m.__func__
def set_class():m.__class__=type(m)
def del_class():del m.__class__
for label,fn_ in (("number set",set_num),("number del",del_num),("local set",set_method),("local del",del_method),("class set",set_class),("class del",del_class)):
    check(label,fn_)
print("close",close(),b.closed,ratio(),m(),m.__self__ is local,m.__func__ is f,f.__self__,f.__dict__["__class__"])
