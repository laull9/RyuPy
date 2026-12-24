class A: pass
class B(A): pass
class C(A): pass
class D(C,B,A): pass
print("valid",D.__mro__==(D,C,B,A,object))
