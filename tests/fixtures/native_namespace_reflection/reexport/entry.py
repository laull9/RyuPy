from facade import read
try:
    print("reexport",getattr(read,"__globals__")["value"])
except NotImplementedError:
    print("reexport-refused")
