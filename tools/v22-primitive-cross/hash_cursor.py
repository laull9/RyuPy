from collections.abc import Hashable as Root, Mapping, Iterable, Iterator
import collections.abc as cabc
class Hashable:
    marker=7
    __hash__=None
class Child(Hashable): pass
class Warm:
    pass
print("before",type(Hashable()) is Hashable,isinstance(Hashable(),Root),issubclass(Child,Root),issubclass(Warm,Root))
cabc.Hashable=Hashable
print("identity",cabc.Hashable is Hashable,issubclass(int,Root),issubclass(int,cabc.Hashable),Hashable.__dict__["marker"])
def restored(self):return 3
Hashable.__hash__=restored
Warm.__hash__=None
print("warm",issubclass(Warm,Root),issubclass(Hashable,Root),issubclass(Child,Root))
class Unrelated:pass
print("register",Mapping.register(Unrelated) is Unrelated)
print("token",issubclass(Warm,Root),issubclass(Hashable,Root),issubclass(Child,Root))
d={"k":7}
for label,value in (("list",[1]),("dict",d),("keys",d.keys()),("values",d.values()),("tuple",(2,)),("str","s"),("bytes",b"b"),("set",{3}),("range",range(4,6))):
    cursor=iter(value)
    t=type(cursor)
    print(label,iter(cursor) is cursor,isinstance(cursor,t),type(iter(value)) is t,isinstance(cursor,Iterator),issubclass(t,Iterator),isinstance(cursor,Iterable),issubclass(t,Iterable),isinstance(cursor,Root),issubclass(t,Root),next(cursor))
