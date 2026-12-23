import abc
class Bare(abc.ABC):
    @abc.abstractmethod
    def value(self): return 1
class Concrete(Bare):
    def value(self):return 2
class Virtual: pass
try:
    Bare()
except TypeError:
    print('abstract')
print('actual',Concrete().value(),issubclass(Concrete,Bare))
print('before',issubclass(Virtual,Bare))
print('return',Bare.register(Virtual) is Virtual)
print('after',isinstance(Virtual(),Bare),issubclass(Virtual,Bare),[c.__name__ for c in Virtual.__mro__])
