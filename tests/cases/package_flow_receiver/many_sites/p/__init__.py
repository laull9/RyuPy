from .initial import value as key
saved=key
print('before',saved)
from .left import *
print('left',key is None,saved)
from .right import *
print('right',key)
from .left import *
print('again',key is None,saved)
