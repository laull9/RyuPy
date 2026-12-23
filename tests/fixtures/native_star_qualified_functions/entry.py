import sys
import umber
u=umber.layers.deep.producer
print(umber.combined([2,3,4,5]),umber.Raw().measure([2,3,4,5]),umber.Raw is umber.Counter)
u.offset=8
print(umber.combined([2,3,4,5]),umber.Counter().measure([2,3,4,5]))
print(umber.layers.label,umber.layers.deep.label,umber.layers.facade.Counter is u.Counter, sys.modules['umber.layers.deep'] is umber.layers.deep)
