class Root:
    def closure(self):
        def inner():
            return __class__
        return inner
class Child(Root):pass
a=Root()
b=Child()
first=a.closure()
second=b.closure()
del a
del b
print("closure",first is not second)
print("owner",first() is Root,second() is Root,second() is not Child)
