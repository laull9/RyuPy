from collections.abc import Iterable, Iterator
d={'k':7}
values=[('list',[11]),('tuple',(12,)),('dict',d),('keys',d.keys()),('values',d.values()),('items',d.items()),('str','s'),('bytes',b'b'),('bytearray',bytearray(b'a')),('set',{13}),('frozen',frozenset({14})),('range',range(4,6))]
for name,value in values:
    cursor=iter(value)
    actual=type(cursor)
    print(name,actual.__name__,isinstance(value,Iterable),issubclass(type(value),Iterable),isinstance(value,Iterator),issubclass(type(value),Iterator))
    print('cursor',type(iter(value)) is actual,isinstance(cursor,actual),iter(cursor) is cursor,isinstance(cursor,Iterable),issubclass(actual,Iterable),isinstance(cursor,Iterator),issubclass(actual,Iterator),next(cursor))
