from collections import namedtuple
from urllib.parse import urlparse
from collections.abc import Hashable
Point=namedtuple('Point','x')
p=Point(1)
u=urlparse('https://example.test/path')
print('types',type(p) is Point,type(u).__name__)
for label,value in [('point',p),('url',u)]:
    print(label,isinstance(value,tuple))
    try:print('instance',isinstance(value,Hashable))
    except NotImplementedError:print('instance refused')
    try:print('class',issubclass(type(value),Hashable))
    except NotImplementedError:print('class refused')
print('exact',isinstance(([],),Hashable))
