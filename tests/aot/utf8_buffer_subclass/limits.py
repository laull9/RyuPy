"""与 CP 路径分开的保守拒绝，检查类体副作用与剩余流的可用性。"""
from io import BytesIO, TextIOWrapper as Writer
events = []
try:
    class Custom(Writer):
        events.append("before")
        def __init__(self, source):
            events.append("init")
        events.append("after")
    print("custom permitted")
except NotImplementedError: print("custom refused")
print(events)
try:
    class Destructor(Writer):
        def __del__(self):
            events.append("destructor")
    print("destructor permitted")
except NotImplementedError: print("destructor refused")
try:
    class Monitor(Writer):
        def flush(self):
            return None
    print("flush permitted")
except NotImplementedError: print("flush refused")

class Single(Writer):
    pass
raw = BytesIO()
s = Single(raw, encoding="utf-8")
try:
    s.flush = lambda: None
    print("assignment permitted")
except NotImplementedError: print("assignment refused")
try:
    class Grand(Single):
        pass
    print("grandchild permitted")
except NotImplementedError: print("grandchild refused")
try:
    print("mro", Single.__mro__[1] is Writer)
except NotImplementedError: print("mro refused")
try:
    print("dict", isinstance(s.__dict__,dict))
except NotImplementedError: print("dict refused")
print(s.write("ok"), s.detach() is raw, raw.getvalue())
