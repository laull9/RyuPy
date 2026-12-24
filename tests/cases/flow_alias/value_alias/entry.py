from initial import value as key
def frozen(arg=key): return arg
def current(): return key
print('before',current(),frozen())
from origin import *
print('after',current(),frozen())
