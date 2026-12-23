def inner():
    raise ValueError("actual")
def outer():
    inner()
try:
    outer()
except ValueError as error:
    head=error.__traceback__
    current=head
    while current.tb_next is not None:
        current=current.tb_next
    f=current.tb_frame
    print("existing trace",head is error.__traceback__,f is current.tb_frame,f.f_code.co_name,current.tb_lineno,f.f_lineno)
    try:
        parent=f.f_back
        print("back",parent.f_code.co_name,parent.f_back.f_code.co_name,parent.f_back.f_back is None)
    except NotImplementedError as problem:
        print("back",type(problem).__name__,str(problem))
    for key in ("f_lasti","f_locals","f_globals","f_builtins","f_trace"):
        try:
            print("field",key,type(getattr(f,key)).__name__)
        except NotImplementedError as problem:
            print("field",key,type(problem).__name__,str(problem))
    try:
        print("code",type(f.f_code.co_code).__name__)
    except NotImplementedError as problem:
        print("code",type(problem).__name__,str(problem))
