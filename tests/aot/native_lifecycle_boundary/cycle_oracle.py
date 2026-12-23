"""CP 对照专用；显式轮次检验循环复活仅一次、弱引用回调先清，绝不将自动时机设为目标。"""
import gc, weakref
events=[]
live=[]
class Ring:
    def __init__(self, name): self.name=name; self.peer=self
    def __del__(self):
        events.append(("finalize",self.name,self.peer is self))
        live.append(self)
def weak(w): events.append(("weak", w() is None))
gc.disable()
r=Ring("a")
w=weakref.ref(r, weak)
del r
print("before",len(events),w() is not None)
gc.collect()
print("after",events, len(live),w() is None)
r=live.pop()
print("revived",gc.is_finalized(r),r.peer is r)
del r
gc.collect()
print("again",events, len(live))
