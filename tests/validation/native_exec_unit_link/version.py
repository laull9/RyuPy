# 按 RyuPy 声明的 3.12.13 目标单独核对，不把 3.9 的不同答案算作跨版本通过。
g = {"factor": 2, "__builtins__": {"offset": 7}}
l = {}
exec("def value(n):\n    return factor * n + offset", g, l)
g["__builtins__"] = {"offset": 101}
print(l["value"](3), l["value"].__globals__ is g)
try:
    exec("invalid =", g)
except SyntaxError as err:
    print(str(err), err.msg, err.filename, err.lineno, err.offset, repr(err.text), err.end_lineno, err.end_offset, err.args)
