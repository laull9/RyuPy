# 有效正文运行时报错要保留已发生的写入，但不能执行错误以后的语句。
def work(fn, g, l):
    return fn("before = 1\nafter = absent + 1\nlate = 7", g, l)
g = {}
exec("pass", g)
l = {}
try:
    work(g["__builtins__"]["exec"], g, l)
except NameError as err:
    print(type(err).__name__, str(err), l["before"], "after" in l, "late" in l, "before" in g)
g["absent"] = 9
print(work(g["__builtins__"]["exec"], g, l), l["after"], l["late"])
