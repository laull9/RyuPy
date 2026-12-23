"""既有普通函数、property 和公开 attrgetter 读取协议不变。"""
from operator import attrgetter
events=[]
class Simple:
    def __enter__(self): events.append("enter");return self
    def __exit__(self,*args): events.append("exit")
s=Simple()
s.__enter__=None
with s as obj:print(obj is s)
print(events)
class PropertyContext:
    @property
    def __enter__(self):
        events.append("get property")
        return lambda:self
    def __exit__(self,*args):pass
p=PropertyContext()
with p as obj:print(obj is p)
class Desc:
    def __get__(self,obj,cls):
        return "class" if obj is None else "real"
class Owner:
    value=Desc()
x=Owner()
get=attrgetter("value")
print(get(x),get(Owner))
x.value="shadow"
print(get(x))
