def rows(tb):
    result=[]
    while tb is not None:
        result.append((tb.tb_frame.f_code.co_name,tb.tb_lineno))
        tb=tb.tb_next
    return result
events=[]
del __name__
try:
    class Missing:
        events.append("body")
        value=7
    print("class",Missing.__module__,Missing.value)
except Exception as error:
    print(type(error).__name__,str(error),rows(error.__traceback__))
print("events",events)
