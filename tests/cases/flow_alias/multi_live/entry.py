from initial import value as key
def current(): return key
old=key
print('before',current() is old,old)
from left import *
print('first',current() is None,old)
from right import *
print('second',current())
import left
left.key=0
from left import *
print('third',current(),left.key,old)
