import sys
def leaf():
    frame=sys._getframe()
    parent=sys._getframe(1)
    root=sys._getframe(2)
    print("live",frame is sys._getframe(0),frame.f_back is parent,parent.f_back is root,root.f_back is None)
    print("names",frame.f_code.co_name,parent.f_code.co_name,root.f_code.co_name,frame.f_code.co_filename.endswith("main.py"))
    return frame,parent,root
def caller():
    return leaf()
try:
    a=caller()
    b=caller()
    print("fresh",a[0] is not b[0],a[1] is not b[1],a[2] is b[2],a[0].f_code is b[0].f_code)
    print("escaped",a[0].f_back is a[1],a[1].f_back is a[2],b[0].f_back is b[1],b[1].f_back is b[2],a[0].f_lineno,a[1].f_lineno)
except (AttributeError,NotImplementedError) as error:
    print("missing",type(error).__name__,str(error))
