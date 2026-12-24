class Root:
    def __init__(self):
        self.x=3
    def defining(self):
        return __class__
    def dictionary(self):
        return self.__dict__
a=Root()
b=Root()
d=a.dictionary()
d["x"]=9
print("same",a.dictionary() is d,vars(a) is d,a.x,b.x,a.dictionary() is not b.dictionary())
