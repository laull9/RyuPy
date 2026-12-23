"""查找、转换、写入、刷新逐层短路；非法 sep/end 在任何输出前拒绝。"""
events=[]
class Stop(Exception): pass
marker=Stop("kept")
class Value:
    def __str__(self):
        events.append("str")
        if mode=="str": raise marker
        return "value"
class Target:
    @property
    def write(self):
        events.append("lookup")
        if mode=="lookup": raise marker
        if mode=="noncallable": return 17
        return self.consume
    def consume(self,value):
        events.append(("write",value))
        if mode=="write": raise marker
    def flush(self):
        events.append("flush")
        if mode=="flush": raise marker
class Opt:
    def __bool__(self):
        events.append("bool")
        if mode=="bool": raise marker
        return True
target=Target()
for mode in ("lookup","str","write","flush","noncallable","bool","ok"):
    events.clear()
    try: print(Value(),file=target,flush=Opt())
    except Stop as exc: print(mode,exc is marker,events)
    except TypeError as exc: print(mode,str(exc),events)
    else: print(mode,events)
mode="options"
for s,e in ((12,"!"),(":",11),(15,14)):
    events.clear()
    try: print(Value(),file=target,sep=s,end=e,flush=Opt())
    except TypeError as exc: print(str(exc),events)
