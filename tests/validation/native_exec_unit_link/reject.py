# 候选专用负例：即使文本内容与已登记的正文完全相同，普通运行时字符串也不可触发执行。
def prepared(f, globals_dict):
    return f("x = 2 + 3", globals_dict)
def dynamic(f, body, globals_dict):
    return f(body, globals_dict)
bootstrap = {}
exec("pass", bootstrap)
real = bootstrap["__builtins__"]["exec"]
a = {}
prepared(real, a)
fresh = {}
try:
    dynamic(real, "".join(["x = ", "2 + 3"]), fresh)
except NotImplementedError:
    print(a["x"], "x" in fresh, "__builtins__" in fresh)
