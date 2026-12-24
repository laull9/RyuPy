# Python 按实际映射存储注解，不因标注类型强制转换右值。
before = __annotations__
old: int
class Binder:
    def __init__(self):
        self.keys = []
    def __setitem__(self, key, value):
        self.keys.append((key, value is str))

binder = Binder()
__annotations__ = binder
b: str = 7
print(list(before), b, binder.keys, __annotations__ is binder)
__annotations__ = []
try:
    d: int = 8
except TypeError:
    print("bad map", d)
__annotations__ = {}
e: float
print(__annotations__["e"] is float)
try:
    print(e)
except NameError:
    print("unbound")
def replace():
    global __annotations__
    __annotations__ = {}
    return int
f: replace() = 9
print(list(__annotations__), f)
