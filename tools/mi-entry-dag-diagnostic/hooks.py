class A:
    def __init_subclass__(cls):
        print("hook",cls.__name__)
class B:
    pass
class D(A,B):
    pass
print("body",D.__mro__==(D,A,B,object))
