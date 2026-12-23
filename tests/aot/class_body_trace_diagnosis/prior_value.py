def chain(tb):
    rows=[]
    while tb is not None:
        frame=tb.tb_frame
        try: name=frame.f_code.co_name
        except NotImplementedError: name="<unregistered>"
        rows.append((name,tb.tb_lineno,frame.f_lineno))
        tb=tb.tb_next
    return rows
Saved="old value"
def fail():
    raise ValueError("class body")
try:
    class Saved:
        marker=fail()
except ValueError as error:
    print("prior value",chain(error.__traceback__))
print("previous identity",Saved=="old value",type(Saved).__name__)
