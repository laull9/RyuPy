class Root:
    def __init__(self, value):
        self.value=value
    def chain(self):
        return "root"
    def owner(self):
        return Root
    def dormant(self):
        return __class__
class Left(Root):
    def chain(self):
        return "left/" + super().chain()
class Right(Root):
    def chain(self):
        return "right/" + super().chain()
class Both(Left,Right):
    def chain(self):
        return "both/" + super().chain()
class Leaf(Both):
    def chain(self):
        return "leaf/" + super().chain()
class Other(Root):
    def chain(self):
        return "other/" + super().chain()
class Tip(Leaf,Other):
    def chain(self):
        return "tip/" + super().chain()
x=Tip(17)
m=x.owner
print("mro",Tip.__mro__==(Tip,Leaf,Both,Left,Right,Other,Root,object),Tip.__bases__==(Leaf,Other),Leaf.__base__ is Both)
print("call",x.chain(),x.value,m() is Root,m.__self__ is x,m.__func__ is Root.owner)
print("type",type(x) is Tip,isinstance(x,Both),isinstance(x,Other),issubclass(Tip,Right))
x.value=31
print("receiver",m() is Root,x.value,Tip.owner is Root.owner)

class Fresh:
    def defining(self):
        return __class__
fresh=Fresh()
print("fresh",fresh.defining() is Fresh)
