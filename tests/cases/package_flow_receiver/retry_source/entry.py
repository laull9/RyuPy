import journal,sys
try: import p
except ValueError: print('failed',journal.attempt,'p' in sys.modules,'p.initial' in sys.modules,'p.leaf' in sys.modules)
saved=sys.modules['p.initial']
import p
print('retry',journal.attempt,p.key,sys.modules['p.initial'] is saved,hasattr(p,'initial'),p.leaf is sys.modules['p.leaf'])
