# 同一普通调用点传入两种 callable，源码完全相同。不能根据实参或变量名猜目标。
def apply(target, g):
    return target("def next_value(v):\n    return offset + v", g)
def replacement(src, g):
    g["seen"] = src.startswith("def next_value")
    return 19
bootstrap = {}
exec("pass", bootstrap)
g = {"offset": 8}
print(apply(replacement, g), g["seen"], "next_value" in g)
p = bootstrap["__builtins__"]["exec"]
print(apply(p, g), g["next_value"](5), g["next_value"].__globals__ is g)
