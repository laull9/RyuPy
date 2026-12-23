# 候选负例：一个静态源已获准也不能使等值的运行时文本可执行。
def prepared(fn, g):
    return fn("out = v + 1", g)
def dynamic(fn, s, g):
    return fn(s, g)
real = exec
g = {"v": 4}
prepared(real, g)
fresh = {"v": 9}
try:
    dynamic(real, "".join(["out = ", "v + 1"]), fresh)
except NotImplementedError:
    print(g["out"], "out" in fresh, "__builtins__" in fresh)
