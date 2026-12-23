import sys
import signalbox
import operator
print(signalbox.captured,operator.gauge,sys.modules['operator'] is operator)
operator.gauge=58
from operator import gauge
print(signalbox.captured,gauge)
