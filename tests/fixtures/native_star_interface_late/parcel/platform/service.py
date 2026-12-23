from .. import base as stride
from functools import partial as binder
def plus(x,y):
    return x+y
def consume(x,y):
    return binder(plus,x)(y)+stride
__all__=['binder']
__all__+=['consume']
