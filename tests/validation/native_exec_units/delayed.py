# 语法错误是运行时调用结果；此前的语句不能提前写入，命名空间仍按 CPython 时机准备。
g = {}
if False:
    exec("dead =", g)
print("entered", len(g))
try:
    exec("should_not_exist = 1\nbad =", g)
except SyntaxError as err:
    print(type(err).__name__, err.filename, err.lineno, "should_not_exist" in g, "__builtins__" in g)
print("continued")
