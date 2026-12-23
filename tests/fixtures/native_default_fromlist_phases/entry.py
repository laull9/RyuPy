import sys,paddle,ledger
first='sentinel';unit='sentinel'
try:
 from paddle import token as first, unit as unit
except ValueError:
 print(first,unit,ledger.calls,'paddle.unit' in sys.modules)
from paddle import token as first, unit as unit
print(first,unit is sys.modules['paddle.unit'],ledger.calls,paddle.token)
prefix=last='sentinel'
try:
 from paddle import token as prefix, absent as last
except ImportError:
 print(prefix,last,paddle.token)
