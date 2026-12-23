# 区分“重复编译同一源码”和“复用同一个代码对象”。这里只测试字符串调用的跨次/单次对象身份。
def text(f, g):
    return f("value = 'text with a space!'", g)
def number(f, g):
    return f("value = 1000", g)
def floating(f, g):
    return f("value = 3.125", g)
def fixed_tuple(f, g):
    return f("value = (1000, 2000)", g)
def ident(f, g):
    return f("value = 'ascii_identifier'", g)
def small(f, g):
    return f("value = 7", g)
def nested(f, g):
    return f("def value():\n    return 'text with a space!'", g)
def pair(factory):
    boot = {}
    exec("pass", boot)
    target = boot["__builtins__"]["exec"]
    a = {}
    b = {}
    factory(target, a)
    factory(target, b)
    return a["value"], b["value"]
for name, factory in [("text", text), ("number", number), ("float", floating), ("tuple", fixed_tuple), ("identifier", ident), ("small", small)]:
    left, right = pair(factory)
    print(name, left is right, left == right)
first, second = pair(nested)
print("nested", first() is first(), first() is second())
