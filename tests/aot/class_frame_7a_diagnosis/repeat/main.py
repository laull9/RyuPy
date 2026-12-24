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
def fail(i):
    raise ValueError("failure")
Repeat="old"
callers=[]
classes=[]
leaves=[]
for i in range(2):
    try:
        class Repeat:
            value=fail(i)
    except ValueError as error:
        chain,caller,owner,leaf=describe(error)
        print("chain",i,chain)
        callers.append(caller)
        classes.append(owner)
        leaves.append(leaf)
    print("binding",Repeat=="old")
print("module",callers[0] is callers[1])
print("leaf",leaves[0] is not leaves[1],leaves[0].f_code is leaves[1].f_code)
if classes[0] is None or classes[1] is None:
    print("class activation missing")
else:
    print("class",classes[0] is not classes[1],classes[0].f_code is classes[1].f_code,classes[0].f_lineno,classes[1].f_lineno)
