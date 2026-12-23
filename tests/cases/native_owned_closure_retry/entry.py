import ledger
try:
    import plugin
except ValueError:
    print("failed",ledger.epoch)
import plugin
old=ledger.old
fresh=plugin.first
print("before",old("open"),fresh("open"),ledger.peer(),plugin.peer())
print("maps",old.__globals__ is ledger.old_map,fresh.__globals__ is plugin.namespace,old.__globals__ is not fresh.__globals__)
try:
    oldcells=old.__closure__
    freshcells=fresh.__closure__
except NotImplementedError as e:
    print("cell-refused",str(e))
else:
    print("generations",oldcells is old.__closure__,oldcells[0] is ledger.peer.__closure__[0],oldcells[0] is not freshcells[0],oldcells[1] is not freshcells[1])
    oldcells[0].cell_contents="aged"
    oldcells[1].cell_contents={"count":20}
    print("mutated-old",old("tick"),ledger.peer(),fresh("tick"),plugin.peer())
    del oldcells[1].cell_contents
    try: ledger.peer()
    except NameError: print("old-empty")
    oldcells[1].cell_contents={"count":40}
    print("restored-old",old("done"),fresh("done"))
old.__globals__["version"]="old-changed"
print("global independent",old("last"),fresh("last"))
