import sys
try:
 import tundra
except AttributeError:
 print('tundra' in sys.modules,'tundra.ice' in sys.modules,'tundra.bridge' in sys.modules)
ice=sys.modules['tundra.ice']
ledger=sys.modules['tundra.ledger']
print(ice.trace(),ledger.__all__)
ledger.missing=23
import tundra
print(tundra.first is ice,tundra.second is sys.modules['tundra.bridge'],tundra.n is None,tundra.finish)
print(hasattr(tundra,'ice'),hasattr(tundra,'bridge'))
