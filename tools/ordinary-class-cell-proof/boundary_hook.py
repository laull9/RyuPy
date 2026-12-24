__class__="module"
class Root:
    def __init_subclass__(cls):
        pass
    def defining(self):
        return __class__
x=Root()
print("ordinary",type(x) is Root)
print("owner",x.defining() is Root,x.defining()=="module")
