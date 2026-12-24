__class__="module"
class Root:
    def local(self):
        __class__="local"
        return __class__
    def parameter(self,__class__):
        return __class__
    def global_read(self):
        global __class__
        return __class__
x=Root()
print(x.local(),x.parameter("parameter"),x.global_read())
