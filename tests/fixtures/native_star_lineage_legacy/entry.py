import p.consumer
import q
import sys
print(p.seen(), q.seen(), p.consumer.value)
from q.leaf import *
print(value, p.consumer is sys.modules['p.consumer'], q.leaf is sys.modules['q.leaf'])
