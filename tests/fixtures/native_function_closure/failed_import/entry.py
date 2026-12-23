def load():
    import producer
    return producer
try:
    load()
except ValueError:
    print("failed")
import ledger
old=ledger.saved
cell=old.__closure__[0]
try:
    again=load()
except NotImplementedError:
    cell.cell_contents=17
    print("retry-refused",ledger.count,old(),cell is old.__closure__[0])
else:
    fresh=again.read
    cell.cell_contents=17
    print("retry",ledger.count,old(),fresh(),cell is not fresh.__closure__[0])
