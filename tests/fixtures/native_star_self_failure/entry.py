import sys
try:
 import tavern
except AttributeError as err:
 print(type(err).__name__,'tavern' in sys.modules,'tavern.beta' in sys.modules)
old=sys.modules['tavern.alpha']
bank=sys.modules['tavern.values']
print(old.val,bank.__all__)
bank.missing=23
import tavern
print(tavern.first is old,hasattr(tavern,'alpha'),tavern.beta is sys.modules['tavern.beta'])
print(tavern.finish())
