import sys
def caught():
    f=sys._getframe()
    try:
        raise ValueError("actual")
    except ValueError as error:
        tb=error.__traceback__
        print("actual",tb is error.__traceback__,tb.tb_frame is f,tb.tb_next is None,tb.tb_lineno,f.f_lineno)
        return f,tb
def invoke():
    return caught()
try:
    frame,tb=invoke()
    print("escape",tb.tb_frame is frame,frame.f_back.f_code.co_name,frame.f_back.f_back.f_code.co_name,tb.tb_lineno,frame.f_lineno)
except (AttributeError,NotImplementedError) as error:
    print("missing",type(error).__name__,str(error))
