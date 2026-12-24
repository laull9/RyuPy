import journal,sys
try: import reader
except TypeError: print('failed',journal.attempt,'leaf' in sys.modules,'reader' in sys.modules)
import reader,leaf
print(journal.attempt,reader.alpha,reader.beta,reader.alpha is leaf.alpha)
