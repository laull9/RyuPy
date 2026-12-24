from collections.abc import Hashable
def f():return 1
class Owner:
    def f(self):return 2
values=[('none',None),('object',object()),('bool',True),('int',1),('wide',2**100),('float',0.5),('complex',complex(1,2)),('str','x'),('bytes',b'x'),('bytearray',bytearray(b'x')),('tuple',([1],)),('frozenset',frozenset({1})),('list',[1]),('dict',{}),('set',{1}),('range',range(3)),('keys',{}.keys()),('values',{}.values()),('items',{}.items()),('listiter',iter([])),('rangeiter',iter(range(1))),('error',ValueError()),('fn',f),('method',Owner().f),('type',int)]
for label,value in values:
    print(label,isinstance(value,Hashable),issubclass(type(value),Hashable))
try:
    hash(([1],))
except TypeError:
    print('nested tuple fails actual hash')
