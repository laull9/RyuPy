"""协议从真实 class descriptor 得到闭包，不能先调用它或取实例遮蔽字段。"""
events=[]
stored=[]
class Access:
    def __init__(self,name): self.name=name
    def __get__(self,receiver,owner):
        events.append(("get",self.name,owner.__name__,receiver.__class__ is owner))
        tag=receiver.label
        def bound(*args):
            events.append(("call",self.name,tag,len(args)))
            if self.name=="enter":
                return receiver
            if args[0] is not None:
                stored.append((args[1],args[2]))
                events.append(("exc",args[0] is ValueError,args[2] is args[1].__traceback__))
            return receiver.suppress
        return bound
class Holder:
    __enter__=Access("enter")
    __exit__=Access("exit")
    def __init__(self,label,suppress=False):
        self.label=label;self.suppress=suppress
class Derived(Holder): pass
r=Derived("child")
r.__enter__=123
r.__exit__=456
with r as resource:
    events.append(("body",resource is r))
marker=ValueError("keep")
with Holder("quiet",True):
    raise marker
print(stored[0][0] is marker,stored[0][1] is marker.__traceback__)
print(events)
