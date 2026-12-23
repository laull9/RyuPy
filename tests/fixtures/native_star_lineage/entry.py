import sys
import ledger
import p
import q
print(p.live() is p.__dict__, q.live() is q.__dict__, p.live() is q.live())
print(ledger.events)
import p.consumer
print(p.consumer.value, q.live()['leaf'] is sys.modules['q.leaf'])
from q.leaf import *
print(value, p.live()['consumer'] is sys.modules['p.consumer'])
print(ledger.events)
del q.live()['leaf']
print('leaf' in q.live())
from q.leaf import *
print(value, 'leaf' in q.live(), ledger.events)
