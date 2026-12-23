import builtins as native
launch=getattr(native,"exec")
def identity():
    return launch
launch("result = 12")
