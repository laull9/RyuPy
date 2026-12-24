class A:
    __slots__=("x",)
class B:
    pass
class D(A,B):
    pass
d=D()
d.x=4
print("slots",d.x,D.__mro__==(D,A,B,object))
