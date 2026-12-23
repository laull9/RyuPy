# 仅原生边界说明：无证明的文本/仿制code/非字典/无权威调用者仍不执行。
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
def refused(label,callback):
    try:
        callback()
    except NotImplementedError:
        print("refused",label)
    else:
        raise AssertionError("unexpected authority: "+label)
boot={}
exec("pass",boot)
b=boot["__builtins__"]
c=issue(compile)
g={"__builtins__":b,"base":5}
l={}
assert execute(c,g,l) is None
print("control",l["result"])
l.clear()
text=builder("result")
refused("same source text",lambda:execute(text,g,l))
class Fake:
    co_filename="calculation.generated.py"
    co_name="<module>"
fake=Fake()
refused("fake code",lambda:execute(fake,g,l))
refused("non dictionary",lambda:execute(c,[],l))
fresh={"base":5}
refused("unproven Legacy caller",lambda:execute(c,fresh,l))
assert fresh=={"base":5} and not l
assert execute(c,g,l) is None
print("recovered",l["result"],events)
