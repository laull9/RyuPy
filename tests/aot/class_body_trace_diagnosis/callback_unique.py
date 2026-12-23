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
try:
    class Callback:
        marker=fail()
except ValueError as error:
    print("callback unique",chain(error.__traceback__))
try:
    print("bound",Callback.__name__)
except NameError:
    print("unpublished")
