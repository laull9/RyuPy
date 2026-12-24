import journal
journal.attempt=journal.attempt+1
print('leaf try',journal.attempt)
def _try():
 if journal.attempt==1: raise ValueError('transient')
_try()
key=11
absent:int
