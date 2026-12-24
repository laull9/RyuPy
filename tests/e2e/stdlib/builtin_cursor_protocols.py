from collections.abc import Iterable, Iterator
d={'k':7}
values=[('list',[11]),('tuple',(12,)),('dict',d),('keys',d.keys()),('values',d.values()),('items',d.items()),('str','s'),('bytes',b'b'),('bytearray',bytearray(b'a')),('set',{13}),('frozen',frozenset({14})),('range',range(4,6))]
for name,value in values:
    cursor=iter(value)
    actual=type(cursor)
    print(name,isinstance(value,Iterable),issubclass(type(value),Iterable),isinstance(value,Iterator),issubclass(type(value),Iterator))
    print('cursor',type(iter(value)) is actual,isinstance(cursor,actual),iter(cursor) is cursor,isinstance(cursor,Iterable),issubclass(actual,Iterable),isinstance(cursor,Iterator),issubclass(actual,Iterator),next(cursor))
cases=[(0,4,1),(-2**63,2**63-1,1),(-2**63,2**63-1,2),(2**63-1,-2**63,-1),(2**63-1,-2**63,-2),(2**63-2,2**63-1,2),(-2**63+1,-2**63,-2),(0,4,2),(1,0,4),(1,0,-2**63)]
for start,stop,step in cases:
    r=range(start,stop,step); cursor=iter(r); actual=type(cursor)
    print(start,stop,step,isinstance(cursor,actual),isinstance(cursor,Iterator),issubclass(actual,Iterator),issubclass(actual,Iterable),next(cursor,'empty'))
