def chain(tb):
    rows=[]
    while tb is not None:
        frame=tb.tb_frame
        try: name=frame.f_code.co_name
        except NotImplementedError: name="<unregistered>"
        rows.append((name,tb.tb_lineno,frame.f_lineno))
        tb=tb.tb_next
    return rows
try:
    class Direct:
        value=1//0
except ZeroDivisionError as error:
    print("direct",type(error).__name__,chain(error.__traceback__))
try:
    print("bound",Direct.__name__)
except NameError:
    print("unpublished")
