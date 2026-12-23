import subject
f=subject.Holder.method
print("call",f(None) is subject.Holder)
try:
    print("class",f.__closure__[0].cell_contents is subject.Holder)
except NotImplementedError:
    print("class-cell-refused")
try:
    f.__closure__=None
except AttributeError:
    print("readonly")
