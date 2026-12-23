from abc import ABCMeta
class Base(metaclass=type):
    pass
print(type(Base) is ABCMeta)
