marker=object()
class I(int):
    pass
class J(int):
    def __pos__(self):
        return marker
class F(float):
    pass
class Z(complex):
    pass
for label,x in (("int-subclass",I(5)),("float-subclass",F(1.25)),("complex-subclass",Z(1+2j))):
    y=+x
    print("H",label,type(y).__name__,repr(y),y is x,sep="|")
print("H","int-subclass-slot",+J(5) is marker,sep="|")
