def factory(value):
    class Local:
        def defining(self):
            return __class__
        def get(self):
            return value
    return Local
A=factory(11)
B=factory(22)
a=A()
b=B()
ma=a.defining
mb=b.defining
print("distinct",A is not B,type(a) is A,type(b) is B,a.get(),b.get())
print("defining",ma() is A,mb() is B,ma() is not B,ma.__func__ is not mb.__func__)
