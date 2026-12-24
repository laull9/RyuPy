import collections.abc as cabc
from collections.abc import Hashable as Saved
class Hashable:pass
cabc.Hashable=Hashable
print('fake',cabc.Hashable is Hashable,issubclass(int,cabc.Hashable),isinstance(1,cabc.Hashable))
print('saved',issubclass(int,Saved),isinstance(1,Saved),issubclass(Hashable,Saved))
