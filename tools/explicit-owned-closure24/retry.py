import ledger
from typed import bump
print("typed",bump(41))
ledger.fail=True
try:
    import plugin
except ValueError:
    print("failed",ledger.generation)
old=ledger.old
old_peer=ledger.old_peer
print("old",old("open"),old_peer())
try:
    before=old.__globals__
except NotImplementedError:
    print("old-map-refused")
    before=None
try:
    import plugin
except NotImplementedError:
    print("retry-refused",old("still"))
else:
    fresh=plugin.current
    print("new",fresh("open"),plugin.peer(),old is not fresh)
    try:
        after=fresh.__globals__
    except NotImplementedError:
        print("new-map-refused")
    else:
        print("generation",before is old.__globals__,before is old_peer.__globals__,after is plugin.__dict__,before is not after)
        before["marker"]="retired"
        plugin.marker="active"
        print("maps-live",old("tick"),fresh("tick"),after["marker"])
        del before["marker"]
        try:
            old_peer()
        except NameError:
            print("old-deleted")
        before["marker"]="restored"
        print("independent",old("done"),fresh("done"))
    try:
        oldcells=old.__closure__
        newcells=fresh.__closure__
    except NotImplementedError:
        print("cell-refused")
    else:
        print("cell-generation",oldcells is old.__closure__,oldcells[0] is old_peer.__closure__[0],newcells[0] is not oldcells[0],newcells[1] is not oldcells[1])
        oldcells[0].cell_contents=50
        oldcells[1].cell_contents="aged"
        print("cell-live",old("last"),fresh("last"))
