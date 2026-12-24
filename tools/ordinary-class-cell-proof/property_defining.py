class Root:
    @property
    def defining(self):
        return __class__
class Child(Root):
    pass
a=Root()
b=Child()
p=Root.defining
print("property",type(a) is Root,type(b) is Child,Child.defining is p,a.defining is Root,b.defining is Root,p.fget(b) is Root)
