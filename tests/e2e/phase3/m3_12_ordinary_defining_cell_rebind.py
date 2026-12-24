class Root:
    def defining(self):
        return __class__
class Child(Root):
    pass
class Other:
    pass
old=Root
a=Child()
m=a.defining
f=old.defining
Root=Other
print("rebind",Root is Other,old is not Root,type(a) is Child,Child.__base__ is old,m.__func__ is f)
print("defining",m() is old,f(a) is old,m() is not Root)
