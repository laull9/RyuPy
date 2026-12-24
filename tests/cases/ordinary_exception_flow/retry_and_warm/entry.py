import journal,sys
try: import left
except TypeError: print('failed',journal.attempts,'leaf' in sys.modules,'left' in sys.modules)
import left,leaf
saved=leaf
old=left.alpha
leaf.alpha=['warm']
import right
print(journal.attempts,old,left.alpha,right.alpha,right.beta,old is left.alpha,right.alpha is leaf.alpha,sys.modules['leaf'] is saved)
