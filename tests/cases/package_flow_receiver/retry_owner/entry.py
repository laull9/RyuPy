import journal,sys
try: import p
except ValueError: print('failed',journal.owners,journal.leaves,'p' in sys.modules,'p.leaf' in sys.modules)
saved=sys.modules['p.leaf']
import p
print('retry',journal.owners,journal.leaves,p.key is saved.key,sys.modules['p.leaf'] is saved,hasattr(p,'leaf'),hasattr(p,'initial'))
