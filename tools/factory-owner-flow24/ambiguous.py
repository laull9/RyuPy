from relay import acquire
from other import create
from typed import bump
if bump(0)==1:
    selected=acquire(True,"orders")
else:
    selected=create("backup")
saved=selected
print("call",saved("open"))
try:
    mapping=saved.__globals__
except NotImplementedError:
    print("ambiguous-refused")
else:
    print("ambiguous-map",mapping["marker"])
