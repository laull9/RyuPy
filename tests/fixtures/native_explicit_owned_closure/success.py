import ledger
from typed import bump
print("typed",bump(41))
import plugin
first,peer=plugin.current,plugin.peer
other,other_peer=plugin.install("audit")
print("start",first("open"),peer(),other("open"),first.__wrapped__ is plugin.canonical)
try:
    view=first.__globals__
except NotImplementedError:
    print("map-refused")
else:
    print("owner",view is peer.__globals__,view is plugin.__dict__,first.__globals__ is view)
    view["marker"]="dict"
    print("dict",first("tick"),plugin.marker,other_peer())
    plugin.marker="module"
    print("module",view["marker"],peer())
    view["extra"]=13
    print("extra",plugin.extra)
    del view["marker"]
    try:
        peer()
    except NameError:
        print("deleted")
    view["marker"]="restored"
    print("restored",first("done"))
    try:
        first.__globals__={}
    except AttributeError:
        print("map-readonly")
try:
    cells=first.__closure__
except NotImplementedError:
    print("cell-refused")
else:
    print("cells",cells is first.__closure__,cells[0] is peer.__closure__[0],cells[1] is peer.__closure__[1],cells[0] is not other.__closure__[0])
    cells[0].cell_contents=40
    cells[1].cell_contents="shifted"
    print("cell-write",first("last"),peer(),other("control"))
    del cells[1].cell_contents
    try:
        peer()
    except NameError:
        print("cell-empty")
    cells[1].cell_contents="ready"
    print("cell-restore",peer())
