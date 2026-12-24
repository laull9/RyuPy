from collections.abc import Iterable, Iterator, Mapping
class Direct:
    def __iter__(self):return self
class Other: pass
class Premissing: pass
print('warm',issubclass(Direct,Iterable),isinstance(Other(),Iterable),isinstance(Premissing(),Iterator))
Direct.__iter__=None
def getiter(self): return self
def getnext(self): raise StopIteration
Other.__iter__=getiter
Premissing.__iter__=getiter
Premissing.__next__=getnext
print('after',issubclass(Direct,Iterable),issubclass(Other,Iterable),isinstance(Premissing(),Iterator))
class NewMapping: pass
print('registered',Mapping.register(NewMapping) is NewMapping)
print('invalidation',issubclass(Direct,Iterable),issubclass(Other,Iterable),isinstance(Premissing(),Iterator))
print('mapping',issubclass(NewMapping,Mapping),issubclass(NewMapping,Iterable),isinstance(NewMapping(),Mapping))
