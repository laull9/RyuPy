import origin
import annotation_hidden
from relay import acquire
from typed import bump
first=acquire(True,"orders")
if bump(0)==1:
    second=acquire(False,"audit")
else:
    second=acquire(True,"backup")
saved=first
print("typed",bump(41))
print("calls",first("open"),second("open"),saved is first)
try:
    mapping=saved.__globals__
except NotImplementedError:
    print("map-refused")
else:
    print("map",mapping is origin.__dict__,mapping is second.__globals__,mapping is first.__globals__)
    mapping["marker"]="changed"
    print("changed",first("tick"),second("tick"),origin.marker)
    del mapping["marker"]
    try:
        first("missing")
    except NameError:
        print("deleted")
    mapping["marker"]="restored"
    print("restored",first("done"),second("done"))
try:
    l=first.__closure__; r=second.__closure__
except NotImplementedError:
    print("cell-refused")
else:
    print("cells",l is saved.__closure__,l[0] is not r[0],l[1] is not r[1])
    l[1].cell_contents="retuned"
    print("cell",first("last"),second("last"))
