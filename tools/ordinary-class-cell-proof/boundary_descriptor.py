__class__="module"
class Descriptor:
    def __get__(self,obj,owner):
        return 7
class Root:
    item=Descriptor()
    def defining(self):
        return __class__
x=Root()
print("descriptor",x.item==7)
print("owner",x.defining() is Root,x.defining()=="module")
