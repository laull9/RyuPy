import builtins as b
from collections.abc import Iterable, MutableSequence, Mapping
class List(list): pass
class ListChild(List): pass
class Dict(dict): pass
class DictChild(Dict): pass
class Str(str): pass
class StrChild(Str): pass
for cls,value,root in [(List,List([1]),b.list),(ListChild,ListChild([2]),b.list),(Dict,Dict(a=1),b.dict),(DictChild,DictChild(a=2),b.dict),(Str,Str('x'),b.str),(StrChild,StrChild('y'),b.str)]:
    print(cls.__name__,b.type(value) is cls,b.isinstance(value,root),b.issubclass(cls,root),b.isinstance(value,b.object),b.issubclass(cls,b.object),b.isinstance(value,Iterable),b.issubclass(cls,Iterable))
print('specific',b.isinstance(ListChild(),MutableSequence),b.isinstance(DictChild(),Mapping),b.isinstance(StrChild(),MutableSequence))
print('scalar',b.isinstance(True,b.int),b.issubclass(b.bool,b.int),b.isinstance(2**100,b.int),b.isinstance(0.5,b.float),b.isinstance(b.complex(0,1),b.complex),b.isinstance([],b.list))
