from initial import value as key
def current(): return key
print('before',current())
from origin import *
print('after',current())
