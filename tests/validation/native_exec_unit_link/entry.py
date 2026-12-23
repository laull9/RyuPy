# 同一调用点：先传普通替代，再传真实内建，重复执行时定义函数的 globals 不能串。
def invoke(callback, g, l):
    return callback("result = scale + 1\ndef calculate(n):\n    return n * scale + magic", g, l)
def replacement(source, g, l):
    print("replacement", source.startswith("result = "), g["scale"], l["scale"])
    return 19
bootstrap = {}
exec("pass", bootstrap)
canonical = bootstrap["__builtins__"]["exec"]
g = {"scale": 3, "__builtins__": {"magic": 11}}
l = {"scale": 7}
print(invoke(replacement, g, l), "result" in l)
print(invoke(canonical, g, l), l["result"], "result" in g)
first = l["calculate"]
print(first(4), first.__globals__ is g, "calculate" in g)
g["scale"] = 5
l["scale"] = 21
g["__builtins__"]["magic"] = 12
g2 = {"scale": 11, "__builtins__": {"magic": 1}}
l2 = {"scale": 31}
invoke(canonical, g2, l2)
second = l2["calculate"]
print(first(4), second(4), l2["result"], second.__globals__ is g2, first is second)
if False:
    exec("dead =", {})
s = {}
try:
    exec("pre = 1\nbad =", s)
except SyntaxError as err:
    print(type(err).__name__, err.filename, err.lineno, err.offset, repr(err.text))
print("pre" in s, "__builtins__" in s)
