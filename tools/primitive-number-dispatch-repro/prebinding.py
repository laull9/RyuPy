n=int("123456789123456789123456789")
print("before",n)
class int:
    pass
print("after",type(int()).__name__)
