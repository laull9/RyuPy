from collections.abc import Hashable
class MetaControl:pass
print('class value',isinstance(MetaControl,Hashable),issubclass(type(MetaControl),Hashable))
MetaControl.__hash__=None
print('class check',issubclass(MetaControl,Hashable))
def f():return 1
values=[('baseerror',BaseException()),('error',Exception()),('keyerror',KeyError()),('typeerror',TypeError()),('valueerror',ValueError()),('runtimeerror',RuntimeError()),('property',property(f)),('static',staticmethod(f)),('class',classmethod(f)),('generator',(x for x in [1]))]
for label,value in values:
    print(label,isinstance(value,Hashable),issubclass(type(value),Hashable))
try:
    issubclass(1,Hashable)
except TypeError:print('bad class')
print('short',issubclass(int,(Hashable,1)),isinstance(1,(Hashable,1)))
try:
    issubclass(list,(Hashable,1))
except TypeError:print('invalid tail')
