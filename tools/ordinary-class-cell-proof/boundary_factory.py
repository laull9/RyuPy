__class__="module"
class Root(object):
    def defining(self):
        return __class__
x=Root()
print("ordinary",type(x) is Root)
print("owner",x.defining() is Root,x.defining()=="module")
