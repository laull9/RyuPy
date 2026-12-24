class Root:
    def defining(self):
        return __class__
    def label(self):
        return "root"
class Child(Root):
    def defining_through_super(self):
        return super().defining()
    def label(self):
        return "child/" + super().label()
x=Child()
print("receiver",type(x) is Child,x.label(),x.defining.__self__ is x)
print("owner",x.defining() is Root,x.defining_through_super() is Root)
