import builtins as b
class float: pass
class list: pass
class dict: pass
class tuple: pass
class str: pass
class bytes: pass
class bytearray: pass
class set: pass
class frozenset: pass
class range: pass
class complex: pass
class int: pass
class bool: pass
class type: pass
class slice: pass
class object: pass
pairs=[(float,b.float),(list,b.list),(dict,b.dict),(tuple,b.tuple),(str,b.str),(bytes,b.bytes),(bytearray,b.bytearray),(set,b.set),(frozenset,b.frozenset),(range,b.range),(complex,b.complex),(int,b.int),(bool,b.bool),(type,b.type),(slice,b.slice)]
for fake,real in pairs:
    x=fake()
    print(fake.__name__,b.type(x) is fake,b.type(x) is real,b.isinstance(x,real),b.issubclass(fake,real),b.isinstance(x,fake),b.issubclass(fake,fake))
print('object',b.isinstance(object(),b.object),b.issubclass(object,b.object),b.type(object()) is object)
