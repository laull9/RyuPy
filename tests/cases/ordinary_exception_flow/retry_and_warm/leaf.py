import journal as _journal
_journal.attempts=_journal.attempts+1
print('attempt',_journal.attempts)
base=['base']
def _value():
 if _journal.attempts==1: raise TypeError('unexpected')
 return ['again']
try:
 alpha=_value()
except ValueError:
 alpha=['caught']
beta=['stable']
