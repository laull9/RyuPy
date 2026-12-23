def chain(tb):
    rows=[]
    while tb is not None:
        frame=tb.tb_frame
        try: name=frame.f_code.co_name
        except NotImplementedError: name="<unregistered>"
        rows.append((name,tb.tb_lineno,frame.f_lineno))
        tb=tb.tb_next
    return rows
def catches():
    try:
        raise ValueError("handled")
    except ValueError as error:
        print("inner",chain(error.__traceback__))
        return 7
class Good:
    value=catches()
print("good",Good.value)
