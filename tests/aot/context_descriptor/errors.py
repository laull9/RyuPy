"""查找、调用、退出的错误类型与旧上下文不应相互污染。"""
events=[]
marker=ValueError("lookup")
class Descriptor:
    def __init__(self,key): self.key=key
    def __get__(self,obj,cls):
        events.append(("get",self.key))
        if mode==self.key+"-fail":raise marker
        if mode==self.key+"-noncall":return None
        def action(*args):
            events.append(("call",self.key))
            if self.key=="enter" and mode=="enter-call":raise marker
            if self.key=="exit" and mode=="exit-call":raise LookupError("cleanup")
            return obj if self.key=="enter" else False
        return action
class Job:
    __enter__=Descriptor("enter")
    __exit__=Descriptor("exit")
for mode in ("enter-fail","exit-fail","enter-noncall","exit-noncall","enter-call","exit-call","ok"):
    events.clear()
    try:
        with Job():
            events.append("body")
            if mode=="exit-call":raise RuntimeError("body")
    except ValueError as exc: print(mode,exc is marker,events)
    except TypeError as exc: print(mode,type(exc).__name__,events)
    except LookupError as exc: print(mode,type(exc.__context__).__name__,events)
    else:print(mode,events)
