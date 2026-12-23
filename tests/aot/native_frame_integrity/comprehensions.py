import sys
def observed(tag):
    frame=sys._getframe()
    parent=frame.f_back
    print(tag,frame.f_code.co_name,parent.f_code.co_name,None if parent.f_back is None else parent.f_back.f_code.co_name)
    return 1
try:
    print([observed("list") for n in range(1)])
except (AttributeError,NotImplementedError) as error:
    print("old list",type(error).__name__,str(error))
try:
    print({n:observed("dict") for n in range(1)})
except (AttributeError,NotImplementedError) as error:
    print("old dict",type(error).__name__,str(error))
try:
    print({observed("set") for n in range(1)})
except (AttributeError,NotImplementedError) as error:
    print("old set",type(error).__name__,str(error))
try:
    print(next(observed("genexpr") for n in range(1)))
except (AttributeError,NotImplementedError) as error:
    print("old genexpr",type(error).__name__,str(error))
