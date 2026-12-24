from .initial import value as key
print('before',key)
from .leaf import *
import journal as _journal
_journal.owners=_journal.owners+1
print('after',key)
if _journal.owners==1: raise ValueError('owner fails')
