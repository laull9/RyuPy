# 普通模块注解：实际字典、表达式副作用及无初值名称不绑定。
events = []
print(__annotations__)
if False:
    dormant: int
def mark(label, value):
    events.append(label)
    if label == "raise":
        raise ValueError("annotation")
    return value
only: mark("only", str)
payload: mark("type", int) = mark("rhs", [1])
already = 4
already: str
try:
    bad: mark("raise", int) = mark("bad_rhs", 7)
except ValueError:
    print("stored", bad, events)
try:
    print(only)
except NameError:
    print("unbound")
print(list(__annotations__), __annotations__["payload"] is int, payload, already)
