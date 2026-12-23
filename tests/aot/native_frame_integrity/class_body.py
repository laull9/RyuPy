import sys
def observed(tag):
    frame=sys._getframe()
    print(tag,frame.f_code.co_name,frame.f_back.f_code.co_name,frame.f_back.f_back.f_code.co_name)
    return 7
try:
    class Demo:
        field=observed("class body")
    print("class value",Demo.field)
except (AttributeError,NotImplementedError) as error:
    print("old",type(error).__name__,str(error))
