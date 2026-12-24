from collections.abc import Hashable
import collections
import types
values=[('deque',collections.deque()),('defaultdict',collections.defaultdict(int)),('counter',collections.Counter()),('ordereddict',collections.OrderedDict()),('memoryview',memoryview(bytearray(b'x')))]
for label,value in values:
    print(label,isinstance(value,Hashable),issubclass(type(value),Hashable))
try:
    hash(values[-1][1])
except ValueError:
    print('writable memory cannot hash')
