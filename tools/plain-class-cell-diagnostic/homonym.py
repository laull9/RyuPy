__class__="module"
def outside():
    return __class__
class Root:
    def local(self):
        __class__="local"
        return __class__
    def global_read(self):
        global __class__
        return __class__
    def defining(self):
        return __class__
class Child(Root):
    pass
x=Child()
print("ordinary",outside(),x.local(),x.global_read())
print("defining",x.defining() is Root,x.defining() is not Child,x.defining() is not __class__)
