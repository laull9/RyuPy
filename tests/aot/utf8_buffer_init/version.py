"""CPython 3.9 与 3.12 的根分配器不同；不能把裸 object.__new__ 两臂都记为通过。"""
from io import TextIOWrapper as W
class Frame(W):
    pass
print(Frame.__new__ is W.__new__, W.__new__ is object.__new__, W.__new__.__self__ is object)
for tp in (W,Frame):
    try:
        blank = object.__new__(tp, object(), keep=True)
        print(type(blank) is tp, blank.buffer is None)
    except TypeError as error: print(str(error))
