from ..initial import value as token
print('before',token)
from .leaf import *
print('after',token is None)
