from abc import abstractmethod
class Mask:
    __name__="finish"
    __qualname__="finish"
    __isabstractmethod__=True
    def __call__(self):
        print("wrong")
m=Mask()
try:
    print(abstractmethod(m) is m)
except NotImplementedError as e:
    print("held",str(e))
