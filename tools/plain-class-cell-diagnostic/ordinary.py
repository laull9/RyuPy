class Root:
    def defining(self):
        return __class__
class Child(Root):
    pass
a=Root()
b=Child()
ma=a.defining
mb=b.defining
print("receiver",type(a) is Root,type(b) is Child,ma.__self__ is a,mb.__self__ is b,ma.__func__ is mb.__func__)
print("defining",ma() is Root,mb() is Root,mb() is not Child,Root.defining(b) is Root)
