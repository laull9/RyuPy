from . import journal as _journal
_journal.attempt=_journal.attempt+1
print('attempt',_journal.attempt)
base=['base']
try:
 alpha=['prefix']
 if _journal.attempt==1: raise TypeError('retry')
 beta=None
except ValueError:
 alpha=['other']
 beta=7
