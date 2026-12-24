class A: pass
class Base: pass
class B(Base): pass
class D(A,B): pass
d=D()
print("graph",D.__mro__==(D,A,B,Base,object),D.__bases__==(A,B),D.__base__ is A,type(d) is D,isinstance(d,A),isinstance(d,B),issubclass(D,Base))
d.value=37
print("field",d.value)
