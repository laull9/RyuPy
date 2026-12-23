import sys,amber
first=second='old-binding'
from amber import value as first, own as second
print(first,second,'amber.own' in sys.modules)
try:
 from amber import value as first, wrong as second
except ModuleNotFoundError as err:
 print(first,second,err.name,amber.value,'amber.wrong' in sys.modules)
