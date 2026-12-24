import math
local=10
Owner="old"
events=[]
def capture(n,value):
    events.append((n,value,Owner))
    return n+value
class Reflect:
    def __init__(self):
        self.value=3
    def touch(self):
        self.extra=4
instance=Reflect()
mapping=vars(instance)
instance.touch()
print("dict",mapping,instance.__dict__ is mapping)
class Owner:
    import math as local
    source=(1,2)
    values=(*tuple(capture(n,local) for n in source if n>0),int(local.sqrt(9)))
    selected=local
print("mixed",Owner.values,Owner.selected is math,events)
print("outside",local,instance.__dict__ is mapping,mapping["extra"])

Signal="previous"
def observe_signal():
    return Signal
if True:
    class Signal:
        seen=observe_signal()
print("control mixed",Signal.seen)
