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
known=ValueError("pending")
def fail():
    raise known
def pending():
    try:
        fail()
    finally:
        print("during finally",native_rows(known.__traceback__),text_rows(traceback.format_exc()))
def outer():
    try:
        pending()
    except ValueError as error:
        print("matched",native_rows(error.__traceback__),text_rows(traceback.format_exc()))
outer()
