"""同名兄弟和根在途同时出现，模块名/类名、基顺序、分派代码均独立。"""
def graph(name):
    origin = """class Ledger:
    def measure(self):
        return 5
print('published')
import palette
"""
    a = """from ledger_model import Ledger as Captured
class Cell(Captured):
    def measure(self):
        return 2 * super().measure()
"""
    b = """from ledger_model import Ledger as StartingPoint
class Cell(StartingPoint):
    def measure(self):
        return 1 + super().measure()
"""
    out = {"entry": "import ledger_model\n", "ledger_model": origin, "palette": """from north_cells import Cell as North
from south_cells import Cell as South
print('different', North is not South)
class Scale(South, North):
    pass
top = South.__bases__[0]
print('shared', North.__bases__[0] is top, Scale.__bases__ == (South,North))
print('mro', Scale.__mro__ == (Scale,South,North,top,object))
print('value', Scale().measure())
""", "north_cells": a, "south_cells": b}
    if name == 'combined':
        return out
    if name == 'combined_decoy':
        out['other_model'] = "class Ledger: pass\n"
        out['north_cells'] = a.replace('class Cell(Captured):', "import ledger_model, other_model\nledger_model.Ledger=other_model.Ledger\nprint('decoy', Captured is not ledger_model.Ledger)\nclass Cell(Captured):") + "ledger_model.Ledger=Captured\n"
        return out
    raise ValueError(name)
EXPECTED = b'published\ndifferent True\nshared True True\nmro True\nvalue 11\n'
