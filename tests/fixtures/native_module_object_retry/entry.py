import sys
try:
 import berth
except AttributeError:
 print('berth' in sys.modules,'berth.ferry' in sys.modules,'berth.pier' in sys.modules)
ferry=sys.modules['berth.ferry']
old=ferry.original
print(old.first is ferry,hasattr(old,'last'),hasattr(old,'pier'))
ledger=sys.modules['berth.ledger']
ledger.missing=23
import berth
print(berth.first is ferry,berth.last is sys.modules['berth.pier'],berth is old)
print(hasattr(berth,'ferry'),berth.pier is berth.last,berth.ready,berth.missing)
