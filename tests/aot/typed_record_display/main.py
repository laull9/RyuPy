"""两种显示槽相互独立；缺 str 时由真实 repr 负责，但检查错误应按请求的槽。"""
from typing import NamedTuple
calls=[]
class Ticket(NamedTuple):
    n:int
    @property
    def twice(self): return self.n*2
    def __repr__(self):
        calls.append(("repr",self.n))
        return "ticket:"+str(self.twice)
class Alert(NamedTuple):
    n:int
    def __str__(self):
        calls.append(("str", self.n))
        return "alert:"+str(self.n)
t=Ticket(3);a=Alert(4)
print(str(t),repr(t),t.__repr__(),repr([t]),repr((t,)))
print(str(a),repr(a),a.__str__(),repr([a]))
print(t.n,tuple(t),isinstance(t,tuple),a[0],calls)
class Pair(NamedTuple):
    x:int
    y:int
    def __repr__(self): return "R"
    def __str__(self): return "S"
p=Pair(x=2,y=5)
print(str(p),repr(p),tuple(p),p._fields,type(p) is Pair)
