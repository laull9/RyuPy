from collections.abc import Iterator
d={'x':1}
pairs=[('set',iter({1}),iter(frozenset({2}))),('key',iter(d),iter(d.keys())),('value-vs-key',iter(d.values()),iter(d)),('item-vs-key',iter(d.items()),iter(d)),('list-vs-tuple',iter([1]),iter((2,))),('range-vs-list',iter(range(2)),iter([1])),('range',iter(range(2)),iter(range(3))),('str-bytes',iter('x'),iter(b'x'))]
for label,a,b in pairs:
    print(label,type(a).__name__,type(b).__name__,type(a) is type(b),isinstance(a,type(b)),issubclass(type(a),Iterator),issubclass(type(b),Iterator))
