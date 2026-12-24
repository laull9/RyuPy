def rows(tb):
    result=[]
    while tb is not None:
        result.append((tb.tb_frame.f_code.co_name,tb.tb_lineno))
        tb=tb.tb_next
    return result
events=[]
try:
    class Bad:
        events.append("body")
        __qualname__=42
        events.append("after")
except Exception as error:
    print(type(error).__name__,str(error),rows(error.__traceback__))
print("events",events)
