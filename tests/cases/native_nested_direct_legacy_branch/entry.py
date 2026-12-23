import ledger
from plugin import expose
from typed import bump
fn=expose()
if ledger.epoch:
    print("unreached",expose.__globals__)
cell=fn.__closure__[0]
print("identity",cell is fn.__closure__[0],cell.cell_contents,bump(41))
cell.cell_contents="checked"
print("events",fn("open"),fn("tick"))
