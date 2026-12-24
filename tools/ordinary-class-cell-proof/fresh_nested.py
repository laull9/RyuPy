def factory():
    class Local:
        def outer(self):
            def inner():
                return __class__
            return inner
    return Local
A=factory()
B=factory()
first=A().outer()
second=B().outer()
print("distinct",A is not B,first is not second)
print("defining",first() is A,second() is B,first() is not B)
