seen=[]
class Replacement:
    pass
def decorate(cls):
    seen.append(cls)
    return Replacement
@decorate
class Root:
    def defining(self):
        return __class__
original=seen[0]
x=original()
m=x.defining
print("publication",Root is Replacement,original is not Replacement,type(x) is original,m.__self__ is x)
print("defining",m() is original,m() is not Root)
