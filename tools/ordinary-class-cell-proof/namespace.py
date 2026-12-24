__class__="module"
class Root:
    before=__class__
    __class__="class attribute"
    def metadata(self):
        return self.__class__
    def defining(self):
        return __class__
x=Root()
print("body",Root.before,x.metadata())
print("defining",x.defining() is Root,type(x) is Root)
