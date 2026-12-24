class A: pass
class B: pass
class C: pass
class D: pass
class Left(A,B): pass
class Right(C,D): pass
class Join(Left,Right): pass
print("valid",Join.__mro__==(Join,Left,A,B,Right,C,D,object))
