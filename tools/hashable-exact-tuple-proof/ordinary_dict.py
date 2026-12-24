class Hashable:pass
mapping=Hashable.__dict__
print('mapping',type(mapping).__name__)
try:
    mapping['probe']=42
except TypeError:
    print('readonly',hasattr(Hashable,'probe'))
else:
    print('writable snapshot',mapping['probe'],hasattr(Hashable,'probe'))
