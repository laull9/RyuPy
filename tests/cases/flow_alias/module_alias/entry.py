import initial as provider
def current(): return provider.label
print('before',current())
from origin import *
print('after',current(),provider.label)
