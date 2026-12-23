# ryupy: pending
# 独立应用：生成信号处理投影函数；字段序列、函数头和返回式用真实有限容器流组合。
events = []

def build_project(name, keys):
    events.append(("projection", name))
    terms = []
    for key in keys:
        terms.append("record['" + key + "'] * scale")
    return "def " + name + "(record):\n    return (" + ", ".join(terms) + ")"

def issue(factory):
    return factory(build_project("project", ("temperature", "pressure", "rpm")), "telemetry.generated.py", "exec")

def callback(source, filename, mode):
    events.append(("callback", filename, mode))
    return (source, filename, mode)

text = build_project("project", ("temperature", "pressure", "rpm"))
print("telemetry source", text, events)
events.clear()
code = issue(compile)
g1 = {"scale": 2}
g2 = {"scale": 3}
l1 = {}
l2 = {}
exec(code, g1, l1)
exec(code, g2, l2)
a, b = l1["project"], l2["project"]
assert a.__globals__ is g1 and b.__globals__ is g2
assert a.__code__ is b.__code__ and a is not b
record = {"temperature": 5, "pressure": 7, "rpm": 11}
print("projection", a(record), b(record), events, code.co_filename)
g2["scale"] = 9
print("project live namespace", b(record))
try:
    a({"temperature": 4, "pressure": 9})
except KeyError as error:
    print("projection failure", error.args)
else:
    raise AssertionError("missing generated error")
print("recovered", a(record))
events.clear()
returned = issue(callback)
assert returned == (text, "telemetry.generated.py", "exec")
print("callback", returned[1:], events)
