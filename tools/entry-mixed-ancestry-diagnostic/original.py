class A: pass
class Base: pass
class B(Base): pass
class D(A,B): pass
print(D())
