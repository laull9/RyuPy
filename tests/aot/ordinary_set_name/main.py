# 已装填 namespace, 真实 owner/name/receiver；类体与钩子都不能看到本次公开名。
events=[]
def peek():
    try:
        return Owner.__name__
    except NameError:
        return "unpublished"
class Descriptor:
    def __init__(self, label):
        self.label=label
    def __set_name__(self, owner, name):
        events.append((self.label, name, owner.tag, owner.__dict__[name] is self, owner.__name__, peek()))
shared=Descriptor("shared")
def make_field():
    events.append(("factory", peek()))
    return shared
class Owner:
    events.append(("body",peek()))
    tag=7
    first=make_field()
    alias=first
print(events)
print(Owner.first is shared, Owner.alias is shared, peek())
class Child(Owner):
    pass
print(Child.first is shared, len(events))
