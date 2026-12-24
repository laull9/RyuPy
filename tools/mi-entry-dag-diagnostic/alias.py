class A:
    def value(self):return 11
class B:
    pass
Alias=A
class D(Alias,B):
    pass
d=D()
print("actual",D.__mro__==(D,A,B,object),d.value(),type(d) is D)
