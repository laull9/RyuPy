import ledger
ledger.epoch=1
from typed import bump
try:
    import plugin
except ValueError:
    print("unreached")
import plugin
fn=plugin.callback
cell=fn.__closure__[0]
print("first-success",ledger.epoch,cell is fn.__closure__[0],cell.cell_contents,bump(41))
cell.cell_contents="checked"
print("events",fn("open"),fn("tick"))
