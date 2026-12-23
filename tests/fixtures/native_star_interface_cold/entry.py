import works
import operator
import sys
print(works.chosen is operator.add,works.reduce_pair(20,22))
saved=operator.add
operator.add=None
try:
    print(works.merge is saved,works.reduce_pair(5,8),sys.modules['operator'] is operator)
finally:
    operator.add=saved
