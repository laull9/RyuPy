"""回调分类/延迟登记与真正调用分开；带副作用或抛错的描述符只在调用时消费。"""
from functools import partial

events = []
class Sink:
    def __init__(self, label): self.label = label
    def submit(self, arg=4): return self.label, arg
sink=Sink("stored")
def call(obj, value):
    try: return obj(arg=value)
    except (TypeError, ValueError) as e: return type(e).__name__,str(e)
def inspect(x):
    try:
        partial(x)
        partial_ok=True
    except TypeError: partial_ok=False
    try:
        iter(x, None)
        it_ok=True
    except TypeError: it_ok=False
    return callable(x), partial_ok, it_ok

class Empty:
    def __getattr__(self,name):
        events.append("miss")
        return sink.submit
empty=Empty()
empty.__call__=sink.submit
print("no slot",inspect(empty),events)
print("real call",call(empty,2),events)

class Custom:
    @property
    def __call__(self):
        self.hits+=1
        events.append(("get",self.hits))
        if self.hits==2: raise ValueError("not yet")
        return sink.submit
    def __init__(self): self.hits=0

obj=Custom()
print("before", inspect(obj), events)
print("property", call(obj,5), call(obj,6), call(obj,7), events)

class First: pass
class Second(First): pass
f,s=First(),Second()
def fn(self,arg=3): return self.label,arg
f.label="first"
s.label="second"
print("absent",inspect(f),inspect(s))
First.__call__=fn
print("inherit",inspect(s),call(f,2),call(s,4))
First.__call__=sink.submit
print("saved",inspect(s),call(f,1),call(s,9))
First.__call__=None
print("none",inspect(s),call(s,2))
del First.__call__
print("deleted",inspect(s),call(s,3))

class Descriptor:
    def __get__(self,obj,owner):
        events.append((obj.label,owner.__name__))
        return sink.submit
class Service: pass
class Proxy(Service): pass
Service.__call__=Descriptor()
px=Proxy()
px.label="proxy"
print("descriptor",inspect(px),call(px,8),events[-1:])

class Built: pass
Built.__call__=len
try: print("builtin", callable(Built()), Built()([3,4,5]))
except TypeError: print("builtin binding failed")
