def recursive(n):
    if n<=1: return 1
    return n*recursive(n-1)
def invoke():
    try: raise ValueError("control")
    except ValueError as error:
        t=error.__traceback__
        print(t is error.__traceback__,t.tb_frame.f_code.co_name,t.tb_lineno)
print(recursive(6),recursive(7))
invoke()
