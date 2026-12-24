from collections.abc import Hashable
mapping=Hashable.__dict__
print('mapping',type(mapping).__name__,mapping['__hash__'] is Hashable.__hash__)
try:
    mapping['probe']=42
except TypeError:
    print('readonly',hasattr(Hashable,'probe'))
else:
    print('writable snapshot',mapping['probe'],hasattr(Hashable,'probe'))
