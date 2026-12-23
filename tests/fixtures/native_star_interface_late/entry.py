import functools
import parcel
old=functools.partial
print(parcel.binder is old,parcel.consume(3,6))
def multiply(a,b):
    return a*b
def change(f,x):
    return old(multiply,x)
functools.partial=change
try:
    print(parcel.binder is old,parcel.consume(3,6))
    from functools import partial as second
    print(second is change,second(multiply,3)(6))
finally:
    functools.partial=old
