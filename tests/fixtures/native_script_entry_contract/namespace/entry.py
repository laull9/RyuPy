import sys
def namespace():
    return globals()
def view():
    return namespace()
def read():
    return value
value = 17
ns = namespace()
print(ns is view(), ns is sys.modules["__main__"].__dict__)
ns["value"] = 23
print(read(), ns["value"])
ns["len"] = 81
print(len)
del ns["len"]
print(len([1, 2, 3]))
