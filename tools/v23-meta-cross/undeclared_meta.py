from abc import ABCMeta
class Declared(metaclass=ABCMeta):
    pass
x=Declared()
print("declared",type(Declared) is ABCMeta,isinstance(x,Declared),Declared.__abstractmethods__)
