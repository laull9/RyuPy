# 独立 compile 调用与 exec 消费分离；记录同一静态源在不同目标与不同实参上的实际结果。
def prepare(factory):
    return factory("result = factor + 1\ndef value(n):\n    return factor * n + bias", "prepared.py", "exec")
def replacement(source, file, mode):
    return (source.startswith("result = "), file, mode)
def apply(runner, code, g, l):
    return runner(code, g, l)
print(prepare(replacement))
first = prepare(compile)
second = prepare(compile)
print(type(first).__name__, first.co_filename, first.co_name, first is second)
g = {"factor": 3, "__builtins__": {"bias": 7}}
l = {"factor": 11}
print("result" in l, "value" in l)
apply(exec, first, g, l)
f = l["value"]
print(l["result"], f(4), f.__globals__ is g, f.__code__.co_filename)
g2 = {"factor": 2, "__builtins__": {"bias": 5}}
l2 = {"factor": 17}
apply(exec, first, g2, l2)
print(l2["result"], l2["value"](4), l2["value"].__globals__ is g2, f(4))
try:
    compile("a = 77\nbad =", "bad-unit.py", "exec")
except SyntaxError as err:
    print(type(err).__name__, err.filename, err.lineno, err.offset, repr(err.text))
