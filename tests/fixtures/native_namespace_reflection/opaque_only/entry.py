from subject import read
import operator
try:
    dictionary=operator.attrgetter("__globals__")(read)
    print("opaque",dictionary["value"])
except NotImplementedError:
    print("opaque-refused")
