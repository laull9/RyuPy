__class__="module"
def staticmethod(fn):
    return fn
class Root:
    @staticmethod
    def defining(self=None):
        return __class__
x=Root()
print("shadow",x.defining() is Root,x.defining()== "module")
