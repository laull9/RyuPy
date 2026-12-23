"""自定义显示方法的真实异常、str 子类结果身份与失败后恢复。"""
from typing import NamedTuple
events=[]
class Text(str): pass
token=Text("layout")
class Marker(NamedTuple):
    n:int
    def __repr__(self): events.append(self.n); return token
m=Marker(8)
print("identity",repr(m) is token,str(m) is token,repr([m]),events)
class Fault(NamedTuple):
    n:int
    def __repr__(self):
        events.append(self.n)
        if self.n<0: raise ValueError("bad record")
        return self.n
for value in (-1,9):
    for fun in (repr,str):
        try: fun(Fault(value))
        except (TypeError,ValueError) as err: print("failed",type(err).__name__,str(err))
print("recover",repr(m) is token,events)
class Tree(NamedTuple):
    value:int
    def __repr__(self):
        if self.value==0: return "leaf"
        return "node("+repr(Tree(self.value-1))+")"
print("tree",repr(Tree(3)))
