def chain(tb):
    rows=[]
    while tb is not None:
        frame=tb.tb_frame
        try: name=frame.f_code.co_name
        except NotImplementedError: name="<unregistered>"
        rows.append((name,tb.tb_lineno,frame.f_lineno))
        tb=tb.tb_next
    return rows
def fail():
    raise ValueError("class body")
def build():
    try:
        class Repeat:
            marker=fail()
    except ValueError as error:
        return error.__traceback__
def find(tb,name):
    while tb is not None:
        frame=tb.tb_frame
        if frame.f_code.co_name==name:
            return frame
        tb=tb.tb_next
    return None
a=build()
b=build()
print("first",chain(a))
print("second",chain(b))
x=find(a,"Repeat")
y=find(b,"Repeat")
if x is None or y is None:
    print("class activation missing")
else:
    print("class identity",x is not y,x.f_code is y.f_code,x.f_code.co_filename.endswith("main.py"))
print("caller identity",a.tb_frame is not b.tb_frame,a.tb_frame.f_code is b.tb_frame.f_code)
