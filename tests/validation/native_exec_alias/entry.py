# 裸名取得真实对象；模块重绑、默认参数、闭包和实参副作用不能改变先前快照。
real = exec
def read():
    return exec
def keep(fn=exec):
    return fn
def lexical(exec):
    def value():
        return exec
    return value
def replacement(source, g):
    return ("other", source.startswith("out = "), g["value"])
def invoke(fn, g):
    return fn("out = value + 1", g)
def rebind(g):
    global exec
    exec = replacement
    return g
print(read() is real, keep() is real, lexical(replacement)() is replacement)
g = {"value": 2}
exec("out = value + 1", rebind(g))
print(g["out"], read() is replacement, keep() is real)
print(invoke(read(), g))
g["value"] = 8
print(invoke(keep(), g), g["out"])
del exec
print(read() is real)
table = g["__builtins__"]
del table["exec"]
try:
    read()
except NameError:
    print("deleted")
try:
    print(invoke(real, g), "exec" in table)
finally:
    table["exec"] = real
print(read() is real)
