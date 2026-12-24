import collections.abc as m
original=m.Iterable
class Iterable:
    def __iter__(self):
        return iter(())
class ABCMeta:
    pass
ABCMeta.__module__="abc"
print("ordinary",type(Iterable) is type,type(ABCMeta) is type,isinstance(Iterable,type),issubclass(Iterable,original),type(Iterable) is type(original))
m.Iterable=Iterable
print("rebind",m.Iterable is Iterable, original is not m.Iterable,type(original).__name__,type(m.Iterable).__name__)
print("remaining",type(m.Mapping) is type(original))
