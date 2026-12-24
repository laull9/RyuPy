import traceback
def native_rows(tb):
    result=[]
    while tb is not None:
        result.append((tb.tb_frame.f_code.co_name,tb.tb_lineno))
        tb=tb.tb_next
    return result
def text_rows(text):
    result=[]
    for line in text.split("\n"):
        if line.startswith("  File "):
            parts=line.split(", in ")
            before=parts[0].split(", line ")
            result.append((parts[1],int(before[1])))
    return result
def leaf():
    raise LookupError("again")
def explicit():
    try:
        leaf()
    except LookupError as error:
        raise error
def bare():
    try:
        leaf()
    except LookupError:
        raise
def receive(fn,tag):
    try:
        fn()
    except LookupError as error:
        print(tag,native_rows(error.__traceback__),text_rows(traceback.format_exc()))
def outer():
    receive(explicit,"explicit")
    receive(bare,"bare")
outer()
