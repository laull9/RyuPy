from collections.abc import Hashable
print('meta',type(Hashable).__name__)
class Concrete(Hashable):
    def __hash__(self):return 4
print('real',isinstance(Concrete(),Hashable),hash(Concrete()),Hashable.__hash__(Concrete()))
class Abstract(Hashable):pass
try:Abstract()
except TypeError:print('abstract')
