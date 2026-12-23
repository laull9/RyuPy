from functools import partial as operation
def difference(a,b):
    return a-b
def total(x,y):
    return operation(difference,x)(y)
__all__=['operation']
__all__+=['total']
