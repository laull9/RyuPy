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
    raise ValueError("stop")
def inner():
    try:
        leaf()
    except ValueError as error:
        head=error.__traceback__
        print("native",native_rows(head))
        for limit in (None,0,1,2,-1,-2):
            text=traceback.format_exc(limit=limit)
            print("limit",limit,text_rows(text),"header","Traceback" in text,"end",text.split("\n")[-2])
        tail=head.tb_next
        head.tb_next=None
        print("cut",native_rows(error.__traceback__),text_rows(traceback.format_exc()))
        head.tb_next=tail
        print("restore",error.__traceback__.tb_next is tail,native_rows(error.__traceback__),text_rows(traceback.format_exc()))
def outer():
    inner()
outer()
print("clear",traceback.format_exc()=="NoneType: None\n")
