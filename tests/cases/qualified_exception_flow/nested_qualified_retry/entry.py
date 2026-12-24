import mesa,sys
from mesa import arc
from mesa.arc import journal
try: import first
except TypeError: print('failed',journal.attempt,'mesa.arc.leaf' in sys.modules,'first' in sys.modules,hasattr(arc,'leaf'))
import first,second
from mesa.arc import leaf
print(journal.attempt,first.base,first.alpha,second.beta,first.alpha is second.alpha,leaf.alpha is second.alpha,arc.leaf is leaf,sys.modules['mesa.arc.leaf'] is leaf)
