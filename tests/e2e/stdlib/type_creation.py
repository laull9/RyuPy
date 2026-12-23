# 三参 type 生成独立的新类，浅拷贝命名空间，保留父类和实例字典身份。
def get(self):
    return self.x

payload = [1]
fields = {"x": int}
ns = {"x": 7, "get": get, "data": payload, "__annotations__": fields}
T = type("T", (), ns)
alias = type
U = alias("T", (object,), ns)
print(T.__name__, T.__module__, T.__qualname__, T.__base__ is object)
print(T is U, type(T) is type, T.__annotations__ is fields)
ns["x"] = 33
payload.append(2)
t = T()
print(t.get(), t.data is payload, T.data, t.__dict__)
t.x = 12
print(t.get(), T.x, t.__dict__)
t.__dict__["x"] = 23
print(t.x, T.x, U.x, isinstance(t, U))
del t.x
print(t.get(), type(t) is T, hasattr(T, "__slots__"))

class Parent:
    z = 4

V = type(*["V", (Parent,), {"y": 2, "__doc__": "hello"}])
v = V()
print(v.y, v.z, V.__base__ is Parent, V.__doc__, isinstance(v, Parent))
Parent.z = 5
v.q = 7
print(v.z, v.__dict__)
W = type("W", (T,), {"x": 9})
w = W()
print(w.get(), W.__base__ is T, w.__dict__, isinstance(w, T))
try:
    type("U", (), {}, bad=1)
except TypeError as e:
    print(str(e))
try:
    type("null\x00name", (), {})
except ValueError as e:
    print(str(e))

def change(value):
    global target
    target = "after"
    return value

target = "before"
print(type(target, change(()), {}).__name__, target)
target = "alias_before"
print(alias(target, change(()), {}).__name__, target)
try:
    type("X", (1,), {})
except TypeError as e:
    print(str(e))
try:
    type("X", (), {"__qualname__": "Outer.Inner"}, x=True)
except TypeError as e:
    print(str(e))
