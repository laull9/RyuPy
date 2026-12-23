import sys
import harbor.bay.tip,harbor
import harbor.bay.tip as original
bay=sys.modules['harbor.bay']
class Public:
 @property
 def tip(self):
  print('getter')
  return 'view'
harbor.bay=Public()
import harbor.bay.tip as shown
import harbor.bay.tip
print('view',shown,harbor is sys.modules['harbor'],original is sys.modules['harbor.bay.tip'])
harbor.bay=None
try:
 import harbor.bay.tip as shown
except ImportError as error:
 print(type(error).__name__,str(error),shown)
class Borrowed:
 __name__='harbor.bay'
harbor.bay=Borrowed()
import harbor.bay.tip as fallback
print('cached',fallback is original,isinstance(harbor.bay,Borrowed))
