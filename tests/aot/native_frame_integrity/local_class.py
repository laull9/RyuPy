import sys
def observed():
    frame=sys._getframe()
    print("local body",frame.f_code.co_name,frame.f_back.f_code.co_name,frame.f_back.f_back.f_code.co_name)
    return 7
def caller():
    class Local:
        field=observed()
    return Local.field
try:
    print("value",caller())
except (AttributeError,NotImplementedError) as error:
    print("old",type(error).__name__,str(error))
