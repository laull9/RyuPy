# 编译一次以两个不同字典执行，前后实际函数、常量与代码对象的身份。
def make_named(factory):
    return factory("value = 'not shared globally!'\ndef result():\n    return (1000, 'not shared globally!')\ndef state():\n    return key", "owner.py", "exec")
def do_text(runner, g):
    return runner("value = 'not shared globally!'\ndef result():\n    return (1000, 'not shared globally!')\ndef state():\n    return key", g)
a = make_named(compile)
b = make_named(compile)
print("code", a is b, a == b, a.co_filename)
g1 = {"key": 3}
g2 = {"key": 7}
g3 = {"key": 11}
g4 = {"key": 13}
g5 = {"key": 17}
exec(a, g1)
exec(a, g2)
exec(b, g3)
do_text(exec, g4)
do_text(exec, g5)
f1, f2, f3 = g1["result"], g2["result"], g3["result"]
print("callables", f1 is f2, f1.__code__ is f2.__code__, f1.__code__ is f3.__code__, f1.__code__.co_filename)
print("pool", g1["value"] is g2["value"], g1["value"] is g3["value"], f1() is f2(), f1()[1] is g2["value"])
print("string", g4["value"] is g5["value"], g4["result"]() is g5["result"](), f1.__code__ is g4["result"].__code__)
g1["key"] = 19
print("owner", g1["state"](), g2["state"](), g3["state"](), f1.__globals__ is g1, f2.__globals__ is g2)
