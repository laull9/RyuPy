class A:
    pass
class B:
    pass
class X(A,B):
    pass
class Y(B,A):
    pass
print("before")
class Bad(X,Y):
    pass
print("unexpected")
