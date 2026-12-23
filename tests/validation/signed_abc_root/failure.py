from abc import ABCMeta
class Old:
    pass
Root=Old
def fail():
    print("old",Root is Old)
    raise ValueError("body")
try:
    class Root(metaclass=ABCMeta):
        x=fail()
except ValueError as e:
    print(str(e),Root is Old)
