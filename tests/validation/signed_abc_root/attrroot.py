import abc
class Base(metaclass=abc.ABCMeta):
    pass
print(isinstance(Base,abc.ABCMeta),type(Base) is abc.ABCMeta,type(Base()) is Base)
