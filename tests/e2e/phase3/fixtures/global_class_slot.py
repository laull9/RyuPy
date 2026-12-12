class Public:
    pass

original = Public

def read():
    return Public

def set_public(value):
    global Public
    Public = value
