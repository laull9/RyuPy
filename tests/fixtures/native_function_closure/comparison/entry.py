def capture(value):
    return (lambda:value).__closure__[0]
a=capture(7)
b=capture(7)
c=capture(8)
print("values",a is not b,a==b,a<c,a<=b,a!=c)
try:
    hash(a)
except TypeError as error:
    print("hash",str(error))
print("type",type(a).__name__,a.__hash__ is None)
n=capture(float("nan"))
print("nan",n==n,n!=n,n<n)
class Result:
    def __eq__(self,other):
        print("callback")
        return "payload"
x=capture(Result())
print("raw",x==x)
del a.cell_contents
print("empty-order",a<b,a==b,c>a)
del b.cell_contents
print("both-empty",a==b,a<=b)
