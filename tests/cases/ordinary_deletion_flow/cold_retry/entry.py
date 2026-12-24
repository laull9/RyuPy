import journal,sys
try: import reader
except ValueError: print('failed',journal.n,'leaf' in sys.modules,'reader' in sys.modules)
import reader,leaf
print('retry',journal.n,reader.alpha,reader.beta,reader.alpha is leaf.alpha)
