from collections.abc import Hashable
print('root',Hashable.__module__,Hashable.__name__,Hashable.__bases__==(object,),sorted(Hashable.__abstractmethods__),Hashable.__hash__(object()))
print('nominal',issubclass(Hashable,Hashable),issubclass(object,Hashable),isinstance(object(),Hashable))
try:
    Hashable()
except TypeError:
    print('abstract')
try:
    Hashable[int]
except TypeError:
    print('non-generic')
