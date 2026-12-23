import io
import sys
class Wrapper(io.TextIOWrapper):
    def __init__(self,*args):print("init")
    def __del__(self):print("del")
class Child(Wrapper):pass
class Other:pass
raw=io.BytesIO()
try:
    Wrapper(raw)
except NotImplementedError:print("new blocked",raw.closed,raw.getvalue())
try:object.__new__(Child)
except NotImplementedError:print("allocate blocked")
except TypeError:print("cpython allocation blocked")
try:
    Child.write(sys.stdout,"borrow")
except NotImplementedError:print("borrow blocked")
