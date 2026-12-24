seen=[]
class Replacement:
    pass
def decorate(cls):
    seen.append(cls().defining() is cls)
    seen.append(cls)
    return Replacement
@decorate
class Root:
    def defining(self):
        return __class__
original=seen[1]
print("during",seen[0],Root is Replacement,original is not Root)
print("after",original().defining() is original)
