import builtins as b
class float:
    pass
v = float()
print(b.type(v) is float, b.type(v) is b.float, b.isinstance(v,b.float), b.issubclass(float,b.float), b.isinstance(v,float), b.isinstance(1.5,b.float))
