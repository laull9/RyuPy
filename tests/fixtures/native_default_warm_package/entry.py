import counter,sys
try:
 import cairn
except ValueError:
 print(counter.attempt,'cairn' in sys.modules,'cairn.node' in sys.modules)
saved=sys.modules['cairn.node']
import cairn
print(counter.attempt,cairn.seen is saved,hasattr(cairn,'node'))
cairn.node=None
from cairn import node as marker
print(marker is None,sys.modules['cairn.node'] is saved)
