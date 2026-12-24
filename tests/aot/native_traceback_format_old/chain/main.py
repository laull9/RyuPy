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
def cause_leaf():
    raise KeyError("cause")
def explicit():
    try:
        cause_leaf()
    except KeyError as original:
        raise ValueError("next") from original
def implicit():
    try:
        cause_leaf()
    except KeyError:
        raise ValueError("next")
def suppressed():
    try:
        cause_leaf()
    except KeyError:
        raise ValueError("next") from None
def observe(action,kind):
    try:
        action()
    except ValueError as error:
        text=traceback.format_exc()
        print(kind,"native",native_rows(error.__traceback__),native_rows(error.__context__.__traceback__))
        print(kind,"format",text_rows(text),"cause","direct cause" in text,"context","During handling" in text)
        print(kind,"without",text_rows(traceback.format_exc(chain=False)))
def outer():
    observe(explicit,"explicit")
    observe(implicit,"implicit")
    observe(suppressed,"suppressed")
outer()
