import builtins
class Number:
    pass
class float(Number):
    def __float__(self):
        print("float conversion")
        return 4.5
class int(Number):
    def __index__(self):
        print("index conversion")
        return 7
    def __int__(self):
        print("int conversion")
        return 8
class complex(Number):
    pass
a=float()
b=int()
c=complex()
print("float", type(a) is float, isinstance(a, builtins.float), issubclass(float, builtins.float))
print("int", type(b) is int, isinstance(b, builtins.int), issubclass(int, builtins.int))
print("complex", type(c) is complex, isinstance(c, builtins.complex), issubclass(complex, builtins.complex))
print("native", isinstance(1.2, builtins.float), isinstance(True, builtins.int), isinstance(builtins.complex(2), builtins.complex))
