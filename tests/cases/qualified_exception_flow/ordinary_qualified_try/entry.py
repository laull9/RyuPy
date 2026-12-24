import orchard,sys
import left
from orchard import leaf
saved=leaf
old=left.token
leaf.token=['fresh']
import right
print(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)
