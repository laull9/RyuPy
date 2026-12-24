import left,leaf,sys
saved=leaf
old=left.alpha
leaf.alpha=['warm']
import right
print(old,left.alpha,right.alpha,right.beta,old is left.alpha,right.alpha is leaf.alpha,sys.modules['leaf'] is saved)
