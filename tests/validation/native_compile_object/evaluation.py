# 即使是已知错误的静态源，替代 callable 收到的也必须是原始参数；先编译，后执行。
def bad(factory):
    return factory("prior = 11\nbroken =", "failure.py", "exec")
events = []
def replacement(source, filename, mode):
    events.append("call")
    return [source.startswith("prior = "), filename, mode]
print("replaced", bad(replacement), events)
try:
    bad(compile)
except SyntaxError as error:
    print("syntax", error.filename, error.lineno, error.offset)
def evaluate(label, value):
    events.append(label)
    return value
def run_events(runner, obj, g):
    return runner(evaluate("code", obj), evaluate("globals", g))
def keep(code, g):
    events.append("body")
    return code.co_filename
code = compile("before=1\nafter=missing+5", "execution.py", "exec")
g = {}
print("unexecuted", "before" in g)
print("exec replaced", run_events(keep,code,g), events, "before" in g)
try:
    run_events(exec,code,g)
except NameError as error:
    print("execution", str(error),g["before"],"after" in g,events)
g["missing"] = 11
print("retry", run_events(exec,code,g),g["after"])
