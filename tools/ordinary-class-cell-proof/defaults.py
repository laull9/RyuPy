__class__="module"
class Root:
    def defining(self,default=__class__):
        return default,__class__
class Child(Root):pass
x=Child()
m=x.defining
print("default",m.__defaults__,m.__self__ is x)
print("value",m()[0],m()[1] is Root,m("explicit")[0],m("explicit")[1] is Root)
