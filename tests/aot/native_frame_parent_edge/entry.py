from model import Observed,Failed

def frame_runner():
    return Observed(7)

def trace_runner():
    return Failed(8)

try:
    frame_runner()
except (AttributeError,NotImplementedError) as error:
    print("old",type(error).__name__,str(error))

try:
    trace_runner()
except ValueError as error:
    names=[]
    tb=error.__traceback__
    while tb is not None:
        try:
            names.append(tb.tb_frame.f_code.co_name)
        except NotImplementedError:
            names.append("<unregistered>")
        tb=tb.tb_next
    print("actual traceback",names,str(error))
