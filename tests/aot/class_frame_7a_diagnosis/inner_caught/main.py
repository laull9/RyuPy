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
def catches():
    try:
        raise LookupError("inside")
    except LookupError as error:
        tb=error.__traceback__
        rows=[]
        while tb is not None:
            rows.append((tb.tb_frame.f_code.co_name,tb.tb_lineno))
            tb=tb.tb_next
        print("inner",rows)
        return 9
if True:
    class Good:
        value=catches()
print("class survived",Good.value)
