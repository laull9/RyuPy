# 独立非第三方场景：投影生成器流入真实普通编译并执行桥；不是compile顶层文字匹配。
events = []

def observe(name):
    events.append(("project", name))
    print("project effect", name)

def build_projection(name, keys):
    observe(name)
    terms = []
    for key in keys:
        terms.append("record['" + key + "'] * scale")
    return "def " + name + "(record):\n    return (" + ", ".join(terms) + ")"

def direct(factory):
    return factory(build_projection("project", ("heat", "flow", "rpm")), "project.indirect.py", "exec")

def compile_execute(source, globals_map, locals_map, factory):
    events.append("before compile")
    print("execute bridge effect")
    code = factory(source, "project.indirect.py", "exec")
    events.append("after compile")
    if factory is compile:
        assert eval(code, globals_map, locals_map) is None
        events.append("after execute")
        return locals_map["project"], code
    return code

def issue(g, l, factory):
    return compile_execute(build_projection("project", ("heat", "flow", "rpm")), g, l, factory)

def callback(source, filename, mode):
    events.append(("callback",filename,mode))
    return (source, filename, mode)

def select_wrapper(wrapper, g, l, factory):
    return wrapper(build_projection("project", ("heat", "flow", "rpm")), g, l, factory)

def other_wrapper(source, globals_map, locals_map, factory):
    events.append("other wrapper")
    return source, globals_map, locals_map, factory is compile

def check_trace(function):
    try:
        function({"heat":4, "flow":9})
    except KeyError as error:
        frame=error.__traceback__
        seen=[]
        while frame is not None:
            code=frame.tb_frame.f_code
            if code.co_filename=="project.indirect.py":
                seen.append((code.co_name, code is function.__code__, frame.tb_lineno))
            frame=frame.tb_next
        print("generated error", error.args, seen)
        assert seen==[("project", True, 2)]
    else:
        raise AssertionError("missing generated error")

record={"heat":5, "flow":7, "rpm":11}
text=build_projection("project", ("heat", "flow", "rpm"))
events.clear()
control=direct(compile)
g0={"scale":2}
l0={}
exec(control,g0,l0)
old=l0["project"]
print("direct control",old(record),events)
check_trace(old)

events.clear()
g={}
l={}
returned=issue(g,l,callback)
assert returned==(text, "project.indirect.py", "exec") and not g and not l
assert events==[("project","project"),"before compile",("callback","project.indirect.py","exec"),"after compile"]
print("replacement compile", returned[1:], events)
events.clear()
a,b,c,d=select_wrapper(other_wrapper,g,l,compile)
assert a==text and b is g and c is l and d
assert events==[("project","project"),"other wrapper"]
print("replacement wrapper",events)

events.clear()
g1={"scale":2}
g2={"scale":3}
l1,l2={},{}
a,code1=issue(g1,l1,compile)
b,code2=issue(g2,l2,compile)
assert a.__globals__ is g1 and b.__globals__ is g2
assert code1 is not code2 and a.__code__ is not b.__code__
assert "project" not in g1 and "project" not in g2
assert events==[("project","project"),"before compile","after compile","after execute"]*2
print("indirect projection",a(record),b(record),code1.co_filename,events)
g2["scale"]=9
print("live namespace",b(record))
check_trace(a)
print("recovered",a(record))
