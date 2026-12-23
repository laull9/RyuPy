def chain(tb):
    rows=[]
    while tb is not None:
        frame=tb.tb_frame
        try: name=frame.f_code.co_name
        except NotImplementedError: name="<unregistered>"
        rows.append((name,tb.tb_lineno,frame.f_lineno))
        tb=tb.tb_next
    return rows
class Manager:
    def __enter__(self):
        print("enter")
    def __exit__(self,kind,error,tb):
        print("exit",tb is error.__traceback__,chain(tb))
        return True
def fail():
    raise ValueError("body")
with Manager():
    class Suppressed:
        value=fail()
print("continued")
try:
    print("bound",Suppressed.__name__)
except NameError:
    print("unpublished")
