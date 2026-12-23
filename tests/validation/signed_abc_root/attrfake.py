import abc
def alternate(name,bases,ns):
    return ns["x"]
abc.ABCMeta=alternate
def body():
    print("body")
    return 18
class Base(metaclass=abc.ABCMeta):
    x=body()
print(Base)
