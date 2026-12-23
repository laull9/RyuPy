"""左侧/反射用户对象接收真实整数，未实现操作不提前转换，失败后继续运行。"""
events=[]
class Rounded(int): pass
v=Rounded(11)
class Reader:
    def __radd__(self,other):
        events.append(("radd",other is v))
        return other
    def __add__(self,other):
        events.append(("add",other is v))
        return NotImplemented
    def __gt__(self,other):
        events.append(("gt",other is v))
        return True
    def __eq__(self,other):
        events.append(("eq",other is v))
        return True
print(v+Reader() is v,v<Reader(),v==Reader(),Reader()==v,events)
try: Reader()+v
except TypeError: print("ni")
for mode in ("div","shift","floatbits"):
    try:
        if mode=="div": v/0
        if mode=="shift": v<<-1
        if mode=="floatbits": v&0.5
    except (ValueError,ZeroDivisionError,TypeError) as err: print(mode,type(err).__name__)
v.__add__="shadow"
v.__bool__="shadow"
v.__hash__="shadow"
print(v.__add__,v.__bool__,v.__hash__,v+3,bool(v),hash(v)==hash(11))
v+=3
print(type(v) is int,v)
