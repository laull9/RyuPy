from collections.abc import Hashable
class Unhashable:
    __hash__=None
class Child(Unhashable):pass
print('before',issubclass(Child,Hashable))
print('register',Hashable.register(Unhashable) is Unhashable)
print('after',issubclass(Child,Hashable),isinstance(Child(),Hashable))
try:hash(Child())
except TypeError:print('actual hash still invalid')
