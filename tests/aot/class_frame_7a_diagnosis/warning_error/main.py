import warnings
def describe(error):
    result=[]
    module_frame=None
    class_frame=None
    leaf_frame=None
    tb=error.__traceback__
    while tb is not None:
        frame=tb.tb_frame
        try:
            name=frame.f_code.co_name
        except NotImplementedError:
            name="<unknown>"
        result.append((name,tb.tb_lineno,frame.f_lineno))
        if name=="<module>":
            module_frame=frame
        elif name=="Repeat" or name=="Defaulted" or name=="WarningFailure":
            class_frame=frame
        elif name=="fail" or name=="default_value":
            leaf_frame=frame
        tb=tb.tb_next
    return result,module_frame,class_frame,leaf_frame
with warnings.catch_warnings():
    warnings.simplefilter("error")
    try:
        class WarningFailure:
            warnings.warn("stop")
    except UserWarning as error:
        chain,caller,owner,leaf=describe(error)
        print("warning exception",chain)
        print("class present",owner is not None)
try:
    print(WarningFailure.__name__)
except NameError:
    print("unpublished")
