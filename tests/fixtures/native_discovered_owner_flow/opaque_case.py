from relay import acquire
from opaque import passthrough
first=acquire(True,"orders")
unproved=passthrough(first)
print("call",unproved("open"),unproved is first)
try:
    mapping=unproved.__globals__
except NotImplementedError:
    print("opaque-refused")
else:
    print("opaque-map",mapping["marker"])
