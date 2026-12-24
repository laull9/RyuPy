class A:
    def __new__(cls,value):
        print("new",value)
        return object.__new__(cls)
    def __init__(self,value):
        self.value=value
class B:
    pass
class D(A,B):
    pass
d=D(23)
print("body",d.value,type(d) is D)
