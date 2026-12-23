# 顶层 LOAD_NAME 与新函数的 LOAD_GLOBAL 不能共用同一查找规则。
g = {"scale": 3, "__builtins__": {"magic": 11}}
l = {"scale": 7}
exec("""out = scale + 1
def calculate(n):
    return n * scale + magic
""", g, l)
calculate = l["calculate"]
print(l["out"], calculate(4), calculate.__globals__ is g, "calculate" in g)
g["scale"] = 5
l["scale"] = 21
g["__builtins__"] = {"magic": 99}
print(calculate(4), l["scale"], g["scale"])
