class Slots:
    __slots__=()
obj=Slots()
try:
    print(obj.__dict__)
except AttributeError:
    print("no-dict")
try:
    obj.__dict__={}
except AttributeError:
    print("no-rebind")
