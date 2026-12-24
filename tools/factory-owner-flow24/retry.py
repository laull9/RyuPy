import ledger
from typed import bump
ledger.fail=True
try:
    import origin
except ValueError:
    print("failed",ledger.generation)
old=ledger.old
print("old",old("open"))
try:
    old_view=old.__globals__
except NotImplementedError:
    print("old-map-refused")
    old_view=None
try:
    from relay import acquire
except NotImplementedError:
    print("retry-refused",old("still"))
else:
    if bump(0)==1:
        fresh=acquire(False,"orders")
    else:
        fresh=acquire(True,"audit")
    saved=fresh
    print("fresh",fresh("open"),old is not fresh,saved is fresh,bump(41))
    try:
        new_view=saved.__globals__
    except NotImplementedError:
        print("new-map-refused")
    else:
        print("generation",old_view is old.__globals__,new_view is fresh.__globals__,old_view is not new_view)
        old_view["marker"]="retired"
        new_view["marker"]="active"
        print("independent",old("tick"),fresh("tick"))
        del old_view["marker"]
        try:
            old("lost")
        except NameError:
            print("old-deleted")
        old_view["marker"]="restored"
        print("restored",old("done"),fresh("done"))
    try:
        oc=old.__closure__; nc=saved.__closure__
    except NotImplementedError:
        print("cell-refused")
    else:
        print("cell-generation",oc is old.__closure__,nc is fresh.__closure__,oc[0] is not nc[0],oc[1] is not nc[1])
        oc[1].cell_contents="aged"
        print("cell-live",old("last"),fresh("last"))
