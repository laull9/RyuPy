class A:
    pass
class B:
    pass
print("before")
class Bad(A,B,A):
    pass
print("unexpected")
