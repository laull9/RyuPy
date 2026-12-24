import journal as _journal
_journal.n=_journal.n+1
alpha=['old']
beta=['stable']
del alpha
print('attempt',_journal.n)
def _attempt():
 if _journal.n==1: raise ValueError('retry')
_attempt()
alpha=['again']
