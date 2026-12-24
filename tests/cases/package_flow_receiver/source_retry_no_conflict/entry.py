import journal,sys
try: import p
except ValueError: print('failed',journal.attempt,'p' in sys.modules,'p.leaf' in sys.modules)
import p
print('retry',journal.attempt,p.key,p.leaf is sys.modules['p.leaf'])
