from abc import ABCMeta
try:
    class Base(metaclass=ABCMeta, option=1):
        pass
except TypeError:
    print("unexpected keyword")
