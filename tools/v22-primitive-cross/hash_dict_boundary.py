from collections.abc import Hashable as Root
class Hashable:
    marker=7
try:
    d=Root.__dict__
    try:
        d["new"]=1
    except TypeError:
        print("root readonly")
    else:
        print("root write",d["new"])
except NotImplementedError:
    print("root refused")
d=Hashable.__dict__
print("ordinary",d["marker"],Hashable.marker)
try:
    d["new"]=3
except TypeError:
    print("ordinary readonly")
else:
    print("ordinary snapshot",d["new"],hasattr(Hashable,"new"))
print("still",issubclass(int,Root),isinstance(1,Root),issubclass(int,Hashable))
