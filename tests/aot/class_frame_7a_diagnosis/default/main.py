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
def default_value():
    raise RuntimeError("default")
Defaulted="prior"
try:
    class Defaulted:
        marker=7
        def read(self, value=default_value()):
            return value
except RuntimeError as error:
    chain,caller,owner,leaf=describe(error)
    print("default",chain)
    print("class present",owner is not None)
print("old name",Defaulted=="prior")
