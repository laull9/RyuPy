def chain(tb):
    rows=[]
    while tb is not None:
        frame=tb.tb_frame
        try: name=frame.f_code.co_name
        except NotImplementedError: name="<unregistered>"
        rows.append((name,tb.tb_lineno,frame.f_lineno))
        tb=tb.tb_next
    return rows
events=[]
def bad_base():
    events.append("base")
    raise ValueError("base")
try:
    class Before(bad_base()):
        events.append("body")
except ValueError as error:
    print("base",chain(error.__traceback__),events)
