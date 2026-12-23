import sys
def pure_leaf(x:int)->int:
    return x+1
def pure_caller(x:int)->int:
    return pure_leaf(x)
def observed():
    frame=sys._getframe()
    print("typed parent",frame.f_code.co_name,frame.f_back.f_code.co_name,frame.f_back.f_back.f_code.co_name)
def typed_observable(x:int)->int:
    observed()
    return x+1
print("pure",pure_caller(4))
try:
    print("typed",typed_observable(5))
except (AttributeError,NotImplementedError) as error:
    print("old typed",type(error).__name__,str(error))
