class Parent:
    def __init__(self,n):
        self.n=n
    def read(self):
        return self.n
class Child(Parent):
    pass
base=Parent(7)
child=Child(9)
mapping=vars(child)
print("separate",base.read(),child.read(),mapping)
mapping["n"]=12
print("inherited",base.read(),child.read(),mapping is vars(child))
