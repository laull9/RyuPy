class Slots:
    __slots__=()
obj=Slots()
try:
    vars(obj)
except TypeError as e:
    print("slot",str(e))
def frame():
    x=7
    try:
        print("frame",vars()["x"])
    except NotImplementedError:
        print("frame-refused")
frame()
try:
    print("class",vars(Slots)["__slots__"])
except NotImplementedError:
    print("class-refused")
