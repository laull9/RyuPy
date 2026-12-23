# 后续静态调用不得让已删除的共享内建复活；恢复前不求值实参。
g = {}
exec("pass", g)
b = g["__builtins__"]
old = b["exec"]
del b["exec"]
calls = []
def arg():
    calls.append(1)
    return g
try:
    exec("not_written = 1", arg())
except NameError as err:
    print(type(err).__name__, str(err), calls, "not_written" in g)
finally:
    b["exec"] = old
exec("written = 2", arg())
print(calls, g["written"], b["exec"] is old)
