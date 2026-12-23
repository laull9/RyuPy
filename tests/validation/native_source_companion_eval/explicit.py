"""只有真实已冻结code与真实显式原生builtins；本用例不授权Legacy自动继承。"""
events=[]
def builder(name):
    events.append("builder")
    return name+" = base + 1"
def bridge(source,factory):
    events.append("bridge")
    return factory(source,"calculation.generated.py","exec")
def issue(factory):
    return bridge(builder("result"),factory)
def execute(code,g,l):
    return eval(code,g,l)
boot={}
exec("pass",boot)
b=boot["__builtins__"]
c=issue(compile)
g={"__builtins__":b,"base":5}
l={}
assert execute(c,g,l) is None and l["result"]==6 and "result" not in g
g2={"__builtins__":b,"base":10}
l2={}
assert execute(c,g2,l2) is None and l2["result"]==11 and "result" not in g2
other=issue(compile)
assert other is not c
assert execute(c,g2,l2) is None and execute(other,g,l) is None
print("code reuse",c.co_filename,c.co_name,l["result"],l2["result"],events)
canonical=b["eval"]
marker=[]
def replacement(code,global_map,local_map):
    assert code is c and global_map is g and local_map is l
    events.append("actual replacement")
    return marker
b["eval"]=replacement
try:
    assert execute(c,g,l) is marker
finally:
    b["eval"]=canonical
assert execute(c,g,l) is None
print("actual replacement and recovery",events)
